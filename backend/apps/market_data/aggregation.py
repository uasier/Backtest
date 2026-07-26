"""把分钟收盘价量重建为 OHLCV，并按沪深交易时段预聚合。"""

from __future__ import annotations

from datetime import date

import pandas as pd

BAR_COLUMNS = ["datetime", "open", "high", "low", "close", "volume"]
INTERVAL_MINUTES = {"5m": 5, "15m": 15, "30m": 30, "60m": 60}
INTERVALS = ("1m", "5m", "15m", "30m", "60m", "1d")
MAX_BARS = 2000


class AggregationError(ValueError):
    """原始数据无法按沪深交易时段聚合。"""


def _normalized_raw_frame(raw_frame: pd.DataFrame) -> pd.DataFrame:
    required = {"datetime", "close", "volume_shares"}
    missing = sorted(required - set(raw_frame.columns))
    if missing:
        raise AggregationError(f"原始分钟数据缺少字段: {missing}")
    if raw_frame.empty:
        raise AggregationError("原始分钟数据为空")
    frame = raw_frame.copy()
    frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True).dt.tz_convert("Asia/Shanghai")
    frame = frame.sort_values("datetime").reset_index(drop=True)
    if frame["datetime"].duplicated().any():
        raise AggregationError("原始分钟时间戳存在重复")
    if frame[["close", "volume_shares"]].isna().any().any():
        raise AggregationError("原始分钟价量存在空值")
    if (frame["close"] <= 0).any() or (frame["volume_shares"] < 0).any():
        raise AggregationError("原始分钟价量包含非法值")
    return frame


def reconstruct_one_minute_bars(raw_frame: pd.DataFrame) -> pd.DataFrame:
    """以分钟收盘路径重建可视化 OHLC，不冒充交易所原始分钟开高低。"""

    frame = _normalized_raw_frame(raw_frame)
    trade_dates = frame["datetime"].dt.date
    previous_close = frame.groupby(trade_dates, sort=False)["close"].shift(1)
    frame["open"] = previous_close.fillna(frame["close"])
    frame["high"] = frame[["open", "close"]].max(axis=1)
    frame["low"] = frame[["open", "close"]].min(axis=1)
    frame["volume"] = frame["volume_shares"].astype("int64")
    return frame[BAR_COLUMNS]


def _session_bucket_columns(frame: pd.DataFrame, interval_minutes: int) -> pd.DataFrame:
    local = frame["datetime"].dt.tz_convert("Asia/Shanghai")
    minute_of_day = local.dt.hour * 60 + local.dt.minute
    morning = minute_of_day.between(9 * 60 + 31, 11 * 60 + 30)
    afternoon = minute_of_day.between(13 * 60 + 1, 15 * 60)
    if not (morning | afternoon).all():
        invalid = frame.loc[~(morning | afternoon), "datetime"].iloc[0]
        raise AggregationError(f"时间戳不在沪深交易时段: {invalid}")
    result = frame.copy()
    result["trade_date"] = local.dt.date
    result["session"] = morning.map({True: 0, False: 1}).astype("int8")
    session_start = morning.map({True: 9 * 60 + 31, False: 13 * 60 + 1})
    result["bucket"] = ((minute_of_day - session_start) // interval_minutes).astype("int64")
    return result


def aggregate_intraday(one_minute: pd.DataFrame, interval_minutes: int) -> pd.DataFrame:
    """按上午/下午各自起点分桶，防止 60 分钟线跨越午休。"""

    if interval_minutes not in INTERVAL_MINUTES.values():
        raise AggregationError(f"不支持的分钟周期: {interval_minutes}")
    frame = _session_bucket_columns(one_minute, interval_minutes)
    grouped = frame.groupby(["trade_date", "session", "bucket"], sort=True, observed=True)
    bars = grouped.agg(
        datetime=("datetime", "last"),
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
    )
    return bars.reset_index(drop=True)[BAR_COLUMNS]


def aggregate_daily(one_minute: pd.DataFrame) -> pd.DataFrame:
    frame = one_minute.copy()
    frame["trade_date"] = frame["datetime"].dt.tz_convert("Asia/Shanghai").dt.date
    bars = frame.groupby("trade_date", sort=True).agg(
        datetime=("datetime", "last"),
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
    )
    return bars.reset_index(drop=True)[BAR_COLUMNS]


def build_interval_frames(raw_frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    one_minute = reconstruct_one_minute_bars(raw_frame)
    result = {"1m": one_minute}
    for interval, minutes in INTERVAL_MINUTES.items():
        result[interval] = aggregate_intraday(one_minute, minutes)
    result["1d"] = aggregate_daily(one_minute)
    return result


def select_interval(start: date, end: date) -> str:
    """按可见自然日跨度选择约 500 至 2000 根 K 线的预生成粒度。"""

    span_days = (end - start).days + 1
    if span_days <= 2:
        return "1m"
    if span_days <= 14:
        return "5m"
    if span_days <= 62:
        return "15m"
    if span_days <= 186:
        return "30m"
    if span_days <= 300:
        return "60m"
    return "1d"


def suggested_interval(requested: str, start: date, end: date) -> str:
    """查询超限后的降级建议：保证严格粗于本次实际触发超限的周期。"""

    policy_interval = select_interval(start, end)
    resolved = policy_interval if requested == "auto" else requested
    candidate_index = max(INTERVALS.index(resolved), INTERVALS.index(policy_interval))
    if INTERVALS[candidate_index] == resolved:
        candidate_index = min(candidate_index + 1, len(INTERVALS) - 1)
    return INTERVALS[candidate_index]
