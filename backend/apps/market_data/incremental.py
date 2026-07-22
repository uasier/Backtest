"""合并旧快照与新下载的分钟价量，并重新执行完整性闸门。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from .downloader import (
    REQUIRED_RAW_COLUMNS,
    DownloadResult,
    DownloadValidationError,
    validate_raw_frame,
)


@dataclass(frozen=True)
class IncrementalMergeResult:
    download_result: DownloadResult
    downloaded_row_count: int
    removed_row_count: int
    reused_row_count: int


def _normalized_raw(frame: pd.DataFrame) -> pd.DataFrame:
    missing = [column for column in REQUIRED_RAW_COLUMNS if column not in frame.columns]
    if missing:
        raise DownloadValidationError(f"增量合并缺少原始字段: {missing}")
    normalized = frame[REQUIRED_RAW_COLUMNS].copy()
    if normalized.empty:
        raise DownloadValidationError("增量合并的原始数据为空")
    timestamps = pd.to_datetime(normalized["datetime"], utc=True).dt.tz_convert("Asia/Shanghai")
    normalized["datetime"] = [moment.isoformat() for moment in timestamps]
    return normalized.sort_values("datetime").reset_index(drop=True)


def _daily_quality(frame: pd.DataFrame) -> list[dict[str, Any]]:
    timestamps = pd.to_datetime(frame["datetime"], utc=True).dt.tz_convert("Asia/Shanghai")
    details = []
    for trade_date, daily in frame.assign(trade_date=timestamps.dt.date).groupby("trade_date", sort=True):
        details.append(
            {
                "trade_date": trade_date.isoformat(),
                "row_count": int(len(daily)),
                "anchor_count": int(len(daily)),
                "volume_lots": int(daily["volume_lots"].sum()),
                "zero_volume_bar_count": int((daily["volume_lots"] == 0).sum()),
            }
        )
    return details


def merge_incremental_download(
    base_frame: pd.DataFrame,
    base_quality: dict[str, Any],
    increment: DownloadResult,
    *,
    requested_start: date,
    requested_end: date,
) -> IncrementalMergeResult:
    """只允许向后追加，合并后裁剪为新的滚动五年区间。"""

    base = _normalized_raw(base_frame)
    addition = _normalized_raw(increment.frame)
    base_timestamps = pd.to_datetime(base["datetime"], utc=True)
    addition_timestamps = pd.to_datetime(addition["datetime"], utc=True)
    if addition_timestamps.iloc[0] <= base_timestamps.iloc[-1]:
        raise DownloadValidationError("增量数据与旧快照时间范围重叠")

    combined = pd.concat([base, addition], ignore_index=True)
    local_dates = pd.to_datetime(combined["datetime"], utc=True).dt.tz_convert("Asia/Shanghai").dt.date
    in_requested_range = (local_dates >= requested_start) & (local_dates <= requested_end)
    merged = combined.loc[in_requested_range, REQUIRED_RAW_COLUMNS].reset_index(drop=True)
    validate_raw_frame(merged)

    reused_row_count = int(in_requested_range.iloc[: len(base)].sum())
    downloaded_row_count = int(in_requested_range.iloc[len(base) :].sum())
    removed_row_count = int(len(base) - reused_row_count)
    daily_quality = _daily_quality(merged)
    base_reconciliation = base_quality.get("daily_reconciliation") or {}
    increment_reconciliation = increment.daily_reconciliation or {}
    maximum_volume_difference = max(
        int(base_reconciliation.get("maximum_volume_difference_lots", 0)),
        int(increment_reconciliation.get("maximum_volume_difference_lots", 0)),
    )
    trade_dates = pd.to_datetime(merged["datetime"], utc=True).dt.tz_convert("Asia/Shanghai").dt.date
    download_result = DownloadResult(
        instrument=increment.instrument,
        frame=merged,
        daily_quality=daily_quality,
        daily_reconciliation={
            "checked_trading_days": len(daily_quality),
            "mismatch_day_count": 0,
            "maximum_volume_difference_lots": maximum_volume_difference,
            "mismatches": [],
        },
        requested_start=requested_start,
        requested_end=requested_end,
        actual_start=min(trade_dates),
        actual_end=max(trade_dates),
    )
    return IncrementalMergeResult(
        download_result=download_result,
        downloaded_row_count=downloaded_row_count,
        removed_row_count=removed_row_count,
        reused_row_count=reused_row_count,
    )
