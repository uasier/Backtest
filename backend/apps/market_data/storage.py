"""行情 Parquet 快照写入、元数据读取与时间范围查询。"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pandas as pd
import pyarrow.parquet as parquet
from django.utils import timezone

from .aggregation import BAR_COLUMNS, INTERVALS, MAX_BARS, build_interval_frames
from .downloader import REQUIRED_RAW_COLUMNS, DownloadResult

SHANGHAI = ZoneInfo("Asia/Shanghai")


class DatasetError(ValueError):
    """行情数据集缺失、越界或超过单次返回上限。"""


class TooManyBarsError(DatasetError):
    def __init__(self, count: int, maximum: int) -> None:
        self.count = count
        self.maximum = maximum
        super().__init__(f"查询结果 {count} 根，超过单次上限 {maximum}")


@dataclass(frozen=True)
class DatasetSnapshot:
    relative_path: str
    metadata: dict


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _safe_dataset_path(root: Path, relative_path: str) -> Path:
    root = root.resolve()
    candidate = (root / relative_path).resolve()
    if candidate != root and root not in candidate.parents:
        raise DatasetError("数据集路径越界")
    return candidate


def write_dataset_snapshot(
    result: DownloadResult,
    root: Path,
    *,
    update_info: Mapping[str, object] | None = None,
) -> DatasetSnapshot:
    """在新目录生成完整快照；只有调用方标记任务成功后才会对查询可见。"""

    dataset_id = f"{timezone.now():%Y%m%dT%H%M%S}-{uuid4().hex[:8]}"
    relative_path = f"{result.instrument.qualified_symbol}/{dataset_id}"
    dataset_dir = _safe_dataset_path(root, relative_path)
    dataset_dir.mkdir(parents=True, exist_ok=False)
    try:
        raw_frame = result.frame.copy()
        raw_frame["datetime"] = pd.to_datetime(raw_frame["datetime"], utc=True).dt.tz_convert("Asia/Shanghai")
        frames = build_interval_frames(raw_frame)
        raw_path = dataset_dir / "raw.parquet"
        raw_frame.to_parquet(raw_path, index=False, compression="zstd")
        paths = {"raw": raw_path}
        for interval, frame in frames.items():
            path = dataset_dir / f"{interval}.parquet"
            frame.to_parquet(path, index=False, compression="zstd")
            paths[interval] = path

        quality = {
            "daily_reconciliation": result.daily_reconciliation,
            "daily_details": result.daily_quality,
            "status": "通过",
        }
        quality_path = dataset_dir / "quality.json"
        quality_path.write_text(
            json.dumps(quality, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        metadata = {
            "generated_at": timezone.now().isoformat(),
            "instrument": result.instrument.to_dict(),
            "coverage": {
                "requested_start_date": result.requested_start.isoformat(),
                "requested_end_date": result.requested_end.isoformat(),
                "actual_start_date": result.actual_start.isoformat(),
                "actual_end_date": result.actual_end.isoformat(),
                "timezone": "Asia/Shanghai",
                "adjustment": "未复权",
            },
            "bar_counts": {interval: int(len(frame)) for interval, frame in frames.items()},
            "files": {
                key: {
                    "name": path.name,
                    "bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                }
                for key, path in paths.items()
            },
            "ohlc": {
                "method": "minute_close_path_reconstruction",
                "description": (
                    "原始源只含分钟收盘与成交量；每个交易日首分钟开盘等于本分钟收盘，"
                    "其余分钟开盘等于上一分钟收盘，高低取开收两者极值。"
                ),
                "aggregation": (
                    "open=第一条open，high=区间最高high，low=区间最低low，"
                    "close=最后一条close，volume=区间成交量之和。"
                ),
            },
            "source": {
                "name": "通达信标准行情公共节点",
                "upstream_project": "hs300-etf-minute-data",
            },
            "update": dict(
                update_info
                or {
                    "mode": "full",
                    "downloaded_row_count": int(len(raw_frame)),
                    "downloaded_start_date": result.actual_start.isoformat(),
                    "downloaded_end_date": result.actual_end.isoformat(),
                    "reused_row_count": 0,
                    "removed_row_count": 0,
                }
            ),
        }
        (dataset_dir / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return DatasetSnapshot(relative_path=relative_path, metadata=metadata)
    except Exception:
        shutil.rmtree(dataset_dir, ignore_errors=True)
        raise


def prune_dataset_snapshots(root: Path, qualified_symbol: str, *, keep: set[str]) -> list[str]:
    """删除该证券目录下不在保留清单中的快照目录，返回被删除的相对路径列表。

    删除不可恢复：保留清单为空时一律不清理，避免调用方查询异常导致全量误删。
    """

    if not keep:
        return []
    try:
        symbol_dir = _safe_dataset_path(root, qualified_symbol)
    except DatasetError:
        return []
    if not symbol_dir.is_dir():
        return []
    removed = []
    for child in sorted(symbol_dir.iterdir()):
        if not child.is_dir():
            continue
        relative = f"{qualified_symbol}/{child.name}"
        if relative in keep:
            continue
        shutil.rmtree(child, ignore_errors=True)
        removed.append(relative)
    return removed


def load_snapshot_metadata(root: Path, relative_path: str) -> dict:
    path = _safe_dataset_path(root, relative_path) / "metadata.json"
    if not path.is_file():
        raise DatasetError("行情数据集元数据不存在")
    return json.loads(path.read_text(encoding="utf-8"))


def load_snapshot_quality(root: Path, relative_path: str) -> dict:
    path = _safe_dataset_path(root, relative_path) / "quality.json"
    if not path.is_file():
        raise DatasetError("行情数据集质量报告不存在")
    return json.loads(path.read_text(encoding="utf-8"))


def load_snapshot_raw(root: Path, relative_path: str) -> pd.DataFrame:
    path = _safe_dataset_path(root, relative_path) / "raw.parquet"
    if not path.is_file():
        raise DatasetError("行情数据集原始 Parquet 不存在")
    return parquet.read_table(
        path,
        columns=REQUIRED_RAW_COLUMNS,
        use_threads=True,
    ).to_pandas()


def query_snapshot_bars(
    root: Path,
    relative_path: str,
    *,
    interval: str,
    start: date,
    end: date,
    max_bars: int = MAX_BARS,
) -> list[dict]:
    """使用 Parquet 时间过滤读取指定范围，拒绝静默截断。"""

    if interval not in INTERVALS:
        raise DatasetError(f"不支持的周期: {interval}")
    if start > end:
        raise DatasetError("开始日期不能晚于结束日期")
    dataset_dir = _safe_dataset_path(root, relative_path)
    parquet_path = dataset_dir / f"{interval}.parquet"
    if not parquet_path.is_file():
        raise DatasetError(f"数据集缺少 {interval} 周期")
    start_time = datetime.combine(start, time.min, SHANGHAI)
    end_time = datetime.combine(end + timedelta(days=1), time.min, SHANGHAI)
    table = parquet.read_table(
        parquet_path,
        columns=BAR_COLUMNS,
        filters=[("datetime", ">=", start_time), ("datetime", "<", end_time)],
        use_threads=True,
    )
    if table.num_rows > max_bars:
        raise TooManyBarsError(table.num_rows, max_bars)
    frame = table.to_pandas().sort_values("datetime")
    bars = []
    for row in frame.itertuples(index=False):
        bars.append(
            {
                "time": int(pd.Timestamp(row.datetime).timestamp()),
                "open": float(row.open),
                "high": float(row.high),
                "low": float(row.low),
                "close": float(row.close),
                "volume": int(row.volume),
            }
        )
    return bars
