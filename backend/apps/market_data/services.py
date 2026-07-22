"""行情提取任务编排、快照选择与 K 线查询服务。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, close_old_connections, transaction
from django.utils import timezone
from loguru import logger

from .aggregation import MAX_BARS, select_interval
from .downloader import NoTradingDaysError, download_raw_data
from .incremental import merge_incremental_download
from .instrument import normalize_symbol
from .models import MarketDataExtraction
from .storage import (
    DatasetError,
    TooManyBarsError,
    load_snapshot_metadata,
    load_snapshot_quality,
    load_snapshot_raw,
    query_snapshot_bars,
    write_dataset_snapshot,
)

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="market-data-extraction")
SHANGHAI = ZoneInfo("Asia/Shanghai")


class MarketDataNotReadyError(ValueError):
    """指定证券还没有完整可查询的数据快照。"""


def five_calendar_years_before(value: date) -> date:
    try:
        return value.replace(year=value.year - 5)
    except ValueError:
        return value.replace(year=value.year - 5, month=2, day=28)


def latest_complete_market_date(now: datetime | None = None) -> date:
    """15:30 前不提取当日，避免把盘中未完成数据当作完整交易日。"""

    current = (now or timezone.now()).astimezone(SHANGHAI)
    candidate = current.date()
    if current.time() < time(15, 30):
        candidate -= timedelta(days=1)
    return candidate


def _latest_successful_or_none(
    symbol: str,
    *,
    exclude_job_id: int | None = None,
) -> MarketDataExtraction | None:
    queryset = MarketDataExtraction.objects.filter(
        symbol=symbol,
        status=MarketDataExtraction.Status.SUCCEEDED,
    ).exclude(dataset_path="")
    if exclude_job_id is not None:
        queryset = queryset.exclude(pk=exclude_job_id)
    return queryset.order_by("-finished_at", "-created_at").first()


@transaction.atomic
def create_extraction(symbol: str, *, user) -> tuple[MarketDataExtraction, bool]:
    """同一代码存在活动任务时幂等返回，避免重复占用公共行情节点。"""

    symbol = normalize_symbol(symbol)
    stale_before = timezone.now() - timedelta(minutes=int(getattr(settings, "MARKET_DATA_STALE_MINUTES", 15)))
    MarketDataExtraction.objects.filter(
        symbol=symbol,
        status__in=(
            MarketDataExtraction.Status.QUEUED,
            MarketDataExtraction.Status.RUNNING,
        ),
        updated_at__lt=stale_before,
    ).update(
        error="后台进程中断且进度已超时，请重新提取",
        finished_at=timezone.now(),
        message="任务超时，已允许重试",
        status=MarketDataExtraction.Status.FAILED,
        updated_at=timezone.now(),
    )
    active = (
        MarketDataExtraction.objects.select_for_update()
        .filter(
            symbol=symbol,
            status__in=(
                MarketDataExtraction.Status.QUEUED,
                MarketDataExtraction.Status.RUNNING,
            ),
        )
        .order_by("-created_at")
        .first()
    )
    if active is not None:
        return active, False
    end = latest_complete_market_date()
    latest_success = _latest_successful_or_none(symbol)
    if (
        latest_success is not None
        and latest_success.actual_end is not None
        and latest_success.requested_end >= end
    ):
        latest_success.message = f"数据已是最新，已检查至 {end.isoformat()}"
        return latest_success, False
    try:
        with transaction.atomic():
            job = MarketDataExtraction.objects.create(
                symbol=symbol,
                requested_start=five_calendar_years_before(end),
                requested_end=end,
                created_by=user if getattr(user, "pk", None) else None,
                message=(
                    "等待后台增量更新"
                    if latest_success is not None and latest_success.actual_end is not None
                    else "等待后台首次提取"
                ),
            )
    except IntegrityError:
        job = (
            MarketDataExtraction.objects.filter(
                symbol=symbol,
                status__in=(
                    MarketDataExtraction.Status.QUEUED,
                    MarketDataExtraction.Status.RUNNING,
                ),
            )
            .order_by("-created_at")
            .get()
        )
        return job, False
    transaction.on_commit(lambda: schedule_extraction(job.pk))
    return job, True


def schedule_extraction(job_id: int) -> None:
    """提交短生命周期后台任务，请求立即返回并由状态接口轮询进度。"""

    future = _EXECUTOR.submit(run_extraction_job, job_id)

    def log_unhandled(done) -> None:
        exception = done.exception()
        if exception is not None:
            logger.error("行情后台任务未捕获异常 job_id={} error={}", job_id, exception)

    future.add_done_callback(log_unhandled)


def _update_progress(job_id: int, completed: int, total: int, message: str) -> None:
    MarketDataExtraction.objects.filter(
        pk=job_id,
        status=MarketDataExtraction.Status.RUNNING,
    ).update(
        completed_days=completed,
        total_days=total,
        message=message[:255],
        updated_at=timezone.now(),
    )


def _finish_without_changes(
    job: MarketDataExtraction,
    base: MarketDataExtraction,
    root: Path,
) -> None:
    """节假日无新数据时复用最后快照，但记录已检查的目标日。"""

    metadata = deepcopy(base.metadata or load_snapshot_metadata(root, base.dataset_path))
    coverage = metadata.setdefault("coverage", {})
    coverage["requested_end_date"] = job.requested_end.isoformat()
    metadata["update"] = {
        "mode": "no_change",
        "base_snapshot": base.dataset_path,
        "checked_through_date": job.requested_end.isoformat(),
        "downloaded_row_count": 0,
        "removed_row_count": 0,
        "reused_row_count": int((metadata.get("bar_counts") or {}).get("1m", 0)),
    }
    MarketDataExtraction.objects.filter(
        pk=job.pk,
        status=MarketDataExtraction.Status.RUNNING,
    ).update(
        actual_end=base.actual_end,
        actual_start=base.actual_start,
        completed_days=0,
        dataset_path=base.dataset_path,
        exchange=base.exchange,
        finished_at=timezone.now(),
        instrument_name=base.instrument_name,
        message="已是最新，没有新增交易日",
        metadata=metadata,
        status=MarketDataExtraction.Status.SUCCEEDED,
        total_days=0,
        updated_at=timezone.now(),
    )


def run_extraction_job(job_id: int) -> None:
    """事务领取任务，下载失败时保留历史成功快照并记录可重试错误。"""

    close_old_connections()
    try:
        with transaction.atomic():
            job = MarketDataExtraction.objects.select_for_update().get(pk=job_id)
            if job.status != MarketDataExtraction.Status.QUEUED:
                return
            job.status = MarketDataExtraction.Status.RUNNING
            job.started_at = timezone.now()
            job.message = "正在解析证券与交易日"
            job.error = ""
            job.save(update_fields=["status", "started_at", "message", "error", "updated_at"])

        root = Path(settings.MARKET_DATA_DIR)
        base = _latest_successful_or_none(job.symbol, exclude_job_id=job.pk)
        download_start = job.requested_start
        if base is not None and base.actual_end is not None:
            download_start = max(job.requested_start, base.actual_end + timedelta(days=1))
            _update_progress(job_id, 0, 0, f"正在检查 {download_start.isoformat()} 之后的新数据")
            if download_start > job.requested_end:
                _finish_without_changes(job, base, root)
                return

        try:
            downloaded = download_raw_data(
                job.symbol,
                download_start,
                job.requested_end,
                workers=int(getattr(settings, "MARKET_DATA_DOWNLOAD_WORKERS", 4)),
                progress_callback=lambda completed, total, message: _update_progress(
                    job_id,
                    completed,
                    total,
                    message,
                ),
            )
        except NoTradingDaysError:
            if base is None:
                raise
            _finish_without_changes(job, base, root)
            return

        processed_days = len(downloaded.daily_quality)
        result = downloaded
        completion_message = "首次五年数据与六个周期已生成"
        update_info = None
        if base is not None and base.actual_end is not None:
            _update_progress(
                job_id,
                processed_days,
                processed_days,
                "正在合并旧快照并重新生成多周期 Parquet",
            )
            merged = merge_incremental_download(
                load_snapshot_raw(root, base.dataset_path),
                load_snapshot_quality(root, base.dataset_path),
                downloaded,
                requested_start=job.requested_start,
                requested_end=job.requested_end,
            )
            result = merged.download_result
            update_info = {
                "mode": "incremental",
                "base_snapshot": base.dataset_path,
                "base_actual_end_date": base.actual_end.isoformat(),
                "downloaded_start_date": downloaded.actual_start.isoformat(),
                "downloaded_end_date": downloaded.actual_end.isoformat(),
                "downloaded_row_count": merged.downloaded_row_count,
                "removed_row_count": merged.removed_row_count,
                "reused_row_count": merged.reused_row_count,
            }
            completion_message = f"增量更新完成，新增 {processed_days} 个交易日"
        _update_progress(
            job_id,
            processed_days,
            processed_days,
            "正在生成多周期 Parquet",
        )
        snapshot = write_dataset_snapshot(result, root, update_info=update_info)
        MarketDataExtraction.objects.filter(
            pk=job_id,
            status=MarketDataExtraction.Status.RUNNING,
        ).update(
            actual_end=result.actual_end,
            actual_start=result.actual_start,
            completed_days=processed_days,
            dataset_path=snapshot.relative_path,
            exchange=result.instrument.exchange,
            finished_at=timezone.now(),
            instrument_name=result.instrument.name,
            message=completion_message,
            metadata=snapshot.metadata,
            status=MarketDataExtraction.Status.SUCCEEDED,
            total_days=processed_days,
            updated_at=timezone.now(),
        )
    except Exception as exc:
        logger.exception("行情提取失败 job_id={} type={}", job_id, type(exc).__name__)
        MarketDataExtraction.objects.filter(pk=job_id).exclude(
            status=MarketDataExtraction.Status.SUCCEEDED
        ).update(
            error=str(exc)[:4000],
            finished_at=timezone.now(),
            message="提取失败，可重新发起",
            status=MarketDataExtraction.Status.FAILED,
            updated_at=timezone.now(),
        )
    finally:
        close_old_connections()


def latest_extraction(symbol: str) -> MarketDataExtraction | None:
    symbol = normalize_symbol(symbol)
    return MarketDataExtraction.objects.filter(symbol=symbol).order_by("-created_at").first()


def latest_successful_extraction(symbol: str) -> MarketDataExtraction:
    symbol = normalize_symbol(symbol)
    job = _latest_successful_or_none(symbol)
    if job is None:
        raise MarketDataNotReadyError(f"{symbol} 尚无可查询数据，请先提取近五年数据")
    return job


def dataset_coverage(symbol: str) -> tuple[MarketDataExtraction, dict]:
    job = latest_successful_extraction(symbol)
    metadata = job.metadata or load_snapshot_metadata(Path(settings.MARKET_DATA_DIR), job.dataset_path)
    return job, metadata


def query_kline(
    symbol: str,
    *,
    start: date,
    end: date,
    interval: str,
) -> dict:
    job, metadata = dataset_coverage(symbol)
    resolved_interval = select_interval(start, end) if interval == "auto" else interval
    try:
        bars = query_snapshot_bars(
            Path(settings.MARKET_DATA_DIR),
            job.dataset_path,
            interval=resolved_interval,
            start=start,
            end=end,
            max_bars=MAX_BARS,
        )
    except TooManyBarsError:
        raise
    except DatasetError as exc:
        raise MarketDataNotReadyError(str(exc)) from exc
    instrument = metadata.get("instrument") or {}
    return {
        "symbol": job.symbol,
        "exchange": job.exchange or instrument.get("exchange", ""),
        "name": job.instrument_name or instrument.get("name", ""),
        "interval": resolved_interval,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "count": len(bars),
        "max_bars": MAX_BARS,
        "bars": bars,
        "ohlc_method": (metadata.get("ohlc") or {}).get("method", ""),
    }
