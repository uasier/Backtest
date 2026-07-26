"""网格回测对已有行情快照的只读适配层。"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from django.conf import settings

from apps.market_data.aggregation import MAX_BARS, select_interval
from apps.market_data.services import (
    MarketDataNotReadyError,
    dataset_coverage,
    five_calendar_years_before,
)
from apps.market_data.storage import DatasetError, TooManyBarsError, query_snapshot_bars
from apps.trading_fees.services import user_trading_fee_decimals, user_trading_fee_values

from .engine import GridBacktestConfig, run_grid_backtest


def _coverage_dates(job, metadata: dict):
    coverage = metadata.get("coverage") or {}
    actual_start = job.actual_start
    actual_end = job.actual_end
    if actual_start is None or actual_end is None:
        raise MarketDataNotReadyError("成功快照缺少可用日期范围")
    return coverage, actual_start, actual_end


def grid_backtest_coverage(symbol: str, *, user=None) -> dict:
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
        raise MarketDataNotReadyError("成功快照在建议回测区间没有日线数据")
    latest_close = bars[-1]["close"]
    close_prices = [bar["close"] for bar in bars]
    instrument = metadata.get("instrument") or {}
    trading_fees, customized_fees = user_trading_fee_values(user)
    return {
        "symbol": job.symbol,
        "exchange": job.exchange or instrument.get("exchange", ""),
        "name": job.instrument_name or instrument.get("name", ""),
        "coverage": coverage,
        "latest_close": latest_close,
        "kline": {"bars": bars, "interval": "1d"},
        "suggested_start": suggested_start.isoformat(),
        "suggested_end": actual_end.isoformat(),
        "defaults": {
            "lower_price": round(min(close_prices) * 0.95, 4),
            "upper_price": round(max(close_prices) * 1.05, 4),
            "grid_mode": "price",
            "price_step": round(float(latest_close) * 0.02, 4) or 1.0,
            "percent_step": 2.0,
            "trade_mode": "quantity",
            "quantity_per_trade": 100,
            "amount_per_trade": 10000.0,
            "initial_position": 0,
            "initial_cash": round(max(100_000, max(close_prices) * 100 * 10 * 1.1), 2),
            **trading_fees,
        },
        "trading_fee_source": "user" if customized_fees else "system",
        "ohlc": metadata.get("ohlc") or {},
    }


def execute_grid_backtest(params: dict, *, user=None) -> dict:
    trading_fees, customized_fees = user_trading_fee_decimals(user)
    job, metadata = dataset_coverage(params["symbol"])
    _, actual_start, actual_end = _coverage_dates(job, metadata)
    if params["start"] < actual_start or params["end"] > actual_end:
        raise MarketDataNotReadyError(
            f"回测范围必须位于 {actual_start.isoformat()} 至 {actual_end.isoformat()}"
        )
    resolved_interval = (
        select_interval(params["start"], params["end"])
        if params["interval"] == "auto"
        else params["interval"]
    )
    try:
        bars = query_snapshot_bars(
            Path(settings.MARKET_DATA_DIR),
            job.dataset_path,
            interval=resolved_interval,
            start=params["start"],
            end=params["end"],
            max_bars=MAX_BARS,
        )
    except TooManyBarsError:
        raise
    except DatasetError as exc:
        raise MarketDataNotReadyError(str(exc)) from exc

    grid_mode = params["grid_mode"]
    # 序列化器保证当前模式对应的字段一定存在；percent_step 以百分数传入，引擎使用小数比例。
    grid_step = (
        params["price_step"]
        if grid_mode == "price"
        else params["percent_step"] / Decimal("100")
    )
    config = GridBacktestConfig(
        lower_price=params["lower_price"],
        upper_price=params["upper_price"],
        grid_mode=grid_mode,
        grid_step=grid_step,
        trade_mode=params["trade_mode"],
        quantity_per_trade=params.get("quantity_per_trade"),
        amount_per_trade=params.get("amount_per_trade"),
        initial_position=params["initial_position"],
        initial_cash=params["initial_cash"],
        commission_rate=trading_fees["commission_rate"],
        min_commission=trading_fees["min_commission"],
        stamp_duty_rate=trading_fees["stamp_duty_rate"],
        slippage_rate=trading_fees["slippage_rate"],
    )
    result = run_grid_backtest(bars, config)
    warnings = [
        "历史行情为未复权数据，分红、送转和除权可能影响跨期结果。",
        "K 线内价格先后顺序不可知；阳线按开低高收、阴线按开高低收模拟。",
        "本次费用由当前账号交易费用设置统一提供，仅用于回测，不代表券商实际结算结果。",
    ]
    ohlc = metadata.get("ohlc") or {}
    if ohlc.get("method") == "minute_close_path_reconstruction":
        warnings.append("分钟 OHLC 由分钟收盘路径重建，并非交易所原始分钟开高低价。")
    if result["metrics"]["skipped_order_count"]:
        warnings.append("部分委托因现金不足、持仓不足或单笔金额不足一手被跳过，请检查资金与参数。")
    if result["trades_truncated"]:
        warnings.append("成交明细超过 2000 条，接口仅返回前 2000 条，统计指标仍包含全部成交。")
    instrument = metadata.get("instrument") or {}
    return {
        "symbol": job.symbol,
        "exchange": job.exchange or instrument.get("exchange", ""),
        "name": job.instrument_name or instrument.get("name", ""),
        "start": params["start"].isoformat(),
        "end": params["end"].isoformat(),
        "interval": resolved_interval,
        "bar_count": len(bars),
        "max_bars": MAX_BARS,
        "execution_assumption": "以首根收盘价为基准挂一买一卖双向委托，成交后以成交价重挂；阳线按开→低→高→收、阴线按开→高→低→收模拟",
        "data_adjustment": (metadata.get("coverage") or {}).get("adjustment", "未复权"),
        "trading_fees": {field: float(value) for field, value in trading_fees.items()},
        "trading_fee_source": "user" if customized_fees else "system",
        "warnings": warnings,
        **result,
    }
