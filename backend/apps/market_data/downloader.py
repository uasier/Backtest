"""复用沪深分钟数据工具的数据源和质量闸门，下载五年原始价量。"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

import pandas as pd

from .instrument import Instrument, normalize_symbol, resolve_market
from .series import DayQuality, SeriesError, anchors_to_rows, minute_end_times
from .tdx_source import DEFAULT_HOSTS, TdxSource

ProgressCallback = Callable[[int, int, str], None]
REQUIRED_RAW_COLUMNS = ["datetime", "close", "volume_lots", "volume_shares"]


class DownloadValidationError(ValueError):
    """下载结果没有通过完整性或日 K 对账。"""


class NoTradingDaysError(DownloadValidationError):
    """请求区间没有任何可下载的交易日。"""


@dataclass(frozen=True)
class DownloadResult:
    instrument: Instrument
    frame: pd.DataFrame
    daily_quality: list[dict[str, Any]]
    daily_reconciliation: dict[str, Any]
    requested_start: date
    requested_end: date
    actual_start: date
    actual_end: date


def _partition(values: list[Any], count: int) -> list[list[Any]]:
    return [values[index::count] for index in range(count) if values[index::count]]


def validate_raw_frame(frame: pd.DataFrame) -> dict[str, Any]:
    missing = [column for column in REQUIRED_RAW_COLUMNS if column not in frame.columns]
    if missing:
        raise DownloadValidationError(f"原始分钟数据缺少字段: {missing}")
    if frame.empty or frame[REQUIRED_RAW_COLUMNS].isna().any().any():
        raise DownloadValidationError("原始分钟数据为空或存在空值")
    timestamps = pd.to_datetime(frame["datetime"], utc=True)
    if timestamps.duplicated().any() or not timestamps.is_monotonic_increasing:
        raise DownloadValidationError("原始分钟时间戳重复或未严格升序")
    local_timestamps = timestamps.dt.tz_convert("Asia/Shanghai")
    trade_dates = local_timestamps.dt.date
    counts = pd.Series(trade_dates).value_counts().sort_index()
    bad_counts = counts[counts != 240]
    if not bad_counts.empty:
        raise DownloadValidationError(f"存在非240条交易日: {bad_counts.to_dict()}")
    positions = pd.Series(range(len(frame)))
    for trade_date, indices in positions.groupby(trade_dates):
        expected = [moment.isoformat() for moment in minute_end_times(trade_date)]
        actual = [moment.isoformat() for moment in local_timestamps.iloc[indices.to_list()]]
        if actual != expected:
            raise DownloadValidationError(f"{trade_date.isoformat()} 分钟时间网格不完整")
    if (frame["close"] <= 0).any() or (frame[["volume_lots", "volume_shares"]] < 0).any().any():
        raise DownloadValidationError("原始分钟数据存在非法价量")
    if not (frame["volume_shares"] == frame["volume_lots"] * 100).all():
        raise DownloadValidationError("手数与股数换算不一致")
    return {
        "row_count": int(len(frame)),
        "trading_day_count": int(len(counts)),
        "first_datetime": frame["datetime"].iloc[0],
        "last_datetime": frame["datetime"].iloc[-1],
    }


def _daily_reconciliation(
    frame: pd.DataFrame,
    daily_rows: Iterable[dict[str, Any]],
    decimal_point: int,
) -> dict[str, Any]:
    local_time = pd.to_datetime(frame["datetime"], utc=True).dt.tz_convert("Asia/Shanghai")
    grouped = (
        frame.assign(trade_date=local_time.dt.date)
        .groupby("trade_date", sort=True)
        .agg(
            close=("close", "last"),
            volume_lots=("volume_lots", "sum"),
        )
    )
    mismatches = []
    maximum_volume_difference_lots = 0
    for daily in daily_rows:
        trade_date = date.fromisoformat(daily["trade_date"])
        actual = grouped.loc[trade_date]
        close_matches = round(float(actual["close"]), decimal_point) == round(
            float(daily["close"]),
            decimal_point,
        )
        volume_difference = int(actual["volume_lots"]) - int(round(daily["vol"]))
        maximum_volume_difference_lots = max(maximum_volume_difference_lots, abs(volume_difference))
        if not close_matches or abs(volume_difference) > 5:
            mismatches.append(
                {
                    "trade_date": trade_date.isoformat(),
                    "close_matches": close_matches,
                    "volume_difference_lots": volume_difference,
                }
            )
    return {
        "checked_trading_days": len(grouped),
        "mismatch_day_count": len(mismatches),
        "maximum_volume_difference_lots": maximum_volume_difference_lots,
        "mismatches": mismatches,
    }


def _download_chunk(
    worker_index: int,
    daily_rows: list[dict[str, Any]],
    instrument: Instrument,
    progress_tick: Callable[[str], None],
) -> tuple[list[dict[str, Any]], list[DayQuality]]:
    rows: list[dict[str, Any]] = []
    quality_rows: list[DayQuality] = []
    with TdxSource(host_offset=worker_index % len(DEFAULT_HOSTS)) as source:
        for daily in daily_rows:
            trade_date = date.fromisoformat(daily["trade_date"])
            failures = []
            for attempt in range(1, 4):
                try:
                    anchors = source.minute_anchors(instrument, trade_date)
                    day_rows, quality = anchors_to_rows(trade_date, anchors, instrument)
                except SeriesError as exc:
                    # 节点返回残缺分钟数据与对账失败同等处理：换节点重试，
                    # 而不是让单个坏节点立刻废弃整个多日下载任务。
                    failures.append(f"第{attempt}次: {exc}")
                    source.failover()
                    continue
                close_matches = round(day_rows[-1]["close"], instrument.decimal_point) == round(
                    float(daily["close"]),
                    instrument.decimal_point,
                )
                volume_difference = quality.volume_lots - int(round(daily["vol"]))
                if close_matches and abs(volume_difference) <= 5:
                    break
                failures.append(f"第{attempt}次: 收盘匹配={close_matches}, 成交量差={volume_difference}手")
                source.failover()
            else:
                raise DownloadValidationError(
                    f"{trade_date.isoformat()} 分钟数据连续3次未通过校验: " + "; ".join(failures)
                )
            rows.extend(day_rows)
            quality_rows.append(quality)
            progress_tick(trade_date.isoformat())
    return rows, quality_rows


def download_raw_data(
    symbol: str,
    start: date,
    end: date,
    *,
    workers: int = 4,
    progress_callback: ProgressCallback | None = None,
) -> DownloadResult:
    """下载完整区间并通过帧校验与日 K 对账，失败时不返回半成品。"""

    if start > end:
        raise ValueError("开始日期不能晚于结束日期")
    if workers < 1:
        raise ValueError("工作线程数至少为1")
    symbol = normalize_symbol(symbol)
    resolve_market(symbol)
    with TdxSource() as source:
        instrument = source.resolve_instrument(symbol)
        daily_rows = source.trading_days(instrument, start, end)
    if not daily_rows:
        raise NoTradingDaysError(f"{instrument.qualified_symbol}在指定区间没有获取到交易日")

    total_days = len(daily_rows)
    progress_lock = threading.Lock()
    completed_days = 0

    def progress_tick(trade_date: str) -> None:
        nonlocal completed_days
        with progress_lock:
            completed_days += 1
            if progress_callback:
                progress_callback(completed_days, total_days, f"已完成 {trade_date}")

    if progress_callback:
        progress_callback(0, total_days, f"已识别 {instrument.qualified_symbol} {instrument.name}")
    chunks = _partition(daily_rows, min(workers, total_days))
    all_rows: list[dict[str, Any]] = []
    all_quality: list[DayQuality] = []
    with ThreadPoolExecutor(max_workers=len(chunks)) as executor:
        futures = {
            executor.submit(_download_chunk, index, chunk, instrument, progress_tick): index
            for index, chunk in enumerate(chunks)
        }
        for future in as_completed(futures):
            rows, quality_rows = future.result()
            all_rows.extend(rows)
            all_quality.extend(quality_rows)

    frame = pd.DataFrame(all_rows).sort_values("datetime").reset_index(drop=True)
    frame = frame[REQUIRED_RAW_COLUMNS]
    validate_raw_frame(frame)
    reconciliation = _daily_reconciliation(frame, daily_rows, instrument.decimal_point)
    if reconciliation["mismatch_day_count"]:
        raise DownloadValidationError(f"分钟数据与日K核对失败: {reconciliation}")
    return DownloadResult(
        instrument=instrument,
        frame=frame,
        daily_quality=[item.to_dict() for item in sorted(all_quality, key=lambda item: item.trade_date)],
        daily_reconciliation=reconciliation,
        requested_start=start,
        requested_end=end,
        actual_start=date.fromisoformat(daily_rows[0]["trade_date"]),
        actual_end=date.fromisoformat(daily_rows[-1]["trade_date"]),
    )
