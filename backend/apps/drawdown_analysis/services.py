"""回撤收益分析对已发布日线快照的只读适配层。"""

from __future__ import annotations

from pathlib import Path

from django.conf import settings

from apps.market_data.aggregation import MAX_BARS
from apps.market_data.services import (
    MarketDataNotReadyError,
    dataset_coverage,
    five_calendar_years_before,
)
from apps.market_data.storage import DatasetError, TooManyBarsError, query_snapshot_bars

from .engine import DrawdownAnalysisConfig, run_drawdown_analysis


def _coverage_dates(job, metadata: dict):
    coverage = metadata.get("coverage") or {}
    actual_start = job.actual_start
    actual_end = job.actual_end
    if actual_start is None or actual_end is None:
        raise MarketDataNotReadyError("成功快照缺少可用日期范围")
    return coverage, actual_start, actual_end


def drawdown_analysis_coverage(symbol: str) -> dict:
    job, metadata = dataset_coverage(symbol)
    coverage, actual_start, actual_end = _coverage_dates(job, metadata)
    suggested_start = max(actual_start, five_calendar_years_before(actual_end))
    try:
        bars = query_snapshot_bars(
            Path(settings.MARKET_DATA_DIR),
            job.dataset_path,
            interval="1d",
            start=suggested_start,
            end=actual_end,
            max_bars=MAX_BARS,
        )
    except DatasetError as exc:
        raise MarketDataNotReadyError(str(exc)) from exc
    if not bars:
        raise MarketDataNotReadyError("成功快照在建议分析区间没有日线数据")
    instrument = metadata.get("instrument") or {}
    return {
        "symbol": job.symbol,
        "exchange": job.exchange or instrument.get("exchange", ""),
        "name": job.instrument_name or instrument.get("name", ""),
        "coverage": coverage,
        "latest_close": bars[-1]["close"],
        "kline": {"bars": bars, "interval": "1d"},
        "suggested_start": suggested_start.isoformat(),
        "suggested_end": actual_end.isoformat(),
        "defaults": {
            "drawdown_threshold": 0.1,
            "target_return": 0.1,
        },
    }


def execute_drawdown_analysis(params: dict) -> dict:
    job, metadata = dataset_coverage(params["symbol"])
    _, actual_start, actual_end = _coverage_dates(job, metadata)
    if params["start"] < actual_start or params["end"] > actual_end:
        raise MarketDataNotReadyError(
            f"分析范围必须位于 {actual_start.isoformat()} 至 {actual_end.isoformat()}"
        )
    try:
        bars = query_snapshot_bars(
            Path(settings.MARKET_DATA_DIR),
            job.dataset_path,
            interval="1d",
            start=params["start"],
            end=params["end"],
            max_bars=MAX_BARS,
        )
    except TooManyBarsError:
        raise
    except DatasetError as exc:
        raise MarketDataNotReadyError(str(exc)) from exc
    result = run_drawdown_analysis(
        bars,
        DrawdownAnalysisConfig(
            drawdown_threshold=params["drawdown_threshold"],
            target_return=params["target_return"],
        ),
    )
    warnings = [
        "回撤和目标收益均按日收盘价计算，候选买点仅用于历史分析，不代表真实成交。",
        "每个达到回撤阈值的交易日独立统计，连续达标会产生多个候选买点。",
        "历史行情为未复权数据，分红、送转和除权可能影响跨期结果。",
    ]
    if result["metrics"]["target_unreached_count"]:
        warnings.append("部分候选买点在分析区间结束前尚未达到目标收益。")
    instrument = metadata.get("instrument") or {}
    return {
        "symbol": job.symbol,
        "exchange": job.exchange or instrument.get("exchange", ""),
        "name": job.instrument_name or instrument.get("name", ""),
        "start": params["start"].isoformat(),
        "end": params["end"].isoformat(),
        "interval": "1d",
        "bar_count": len(bars),
        "max_bars": MAX_BARS,
        "analysis_assumption": (
            "以区间内运行最高收盘价计算逐日回撤；候选日收盘作为买入基准，"
            "从下一交易日起寻找首次收盘达到目标收益的日期"
        ),
        "data_adjustment": (metadata.get("coverage") or {}).get("adjustment", "未复权"),
        "warnings": warnings,
        **result,
    }
