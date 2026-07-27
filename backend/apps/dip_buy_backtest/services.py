"""下跌加仓回测对已有日线快照的只读适配层。"""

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
from apps.trading_fees.services import user_trading_fee_decimals, user_trading_fee_values

from .engine import (
    DAILY_DROP_STRATEGY,
    DRAWDOWN_BUY_STRATEGY,
    POSITION_LOSS_STRATEGY,
    DipBuyBacktestConfig,
    run_dip_buy_backtest,
)


def _coverage_dates(job, metadata: dict):
    coverage = metadata.get("coverage") or {}
    actual_start = job.actual_start
    actual_end = job.actual_end
    if actual_start is None or actual_end is None:
        raise MarketDataNotReadyError("成功快照缺少可用日期范围")
    return coverage, actual_start, actual_end


def _down_add_backtest_coverage(symbol: str, *, strategy_type: str, user=None) -> dict:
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
    highest_close = max(bar["close"] for bar in bars)
    instrument = metadata.get("instrument") or {}
    trading_fees, customized_fees = user_trading_fee_values(user)
    strategy_defaults = {
        DAILY_DROP_STRATEGY: {"drop_threshold": 0.03},
        DRAWDOWN_BUY_STRATEGY: {"drawdown_threshold": 0.02},
        POSITION_LOSS_STRATEGY: {"position_loss_threshold": 0.02},
    }[strategy_type]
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
            "strategy_type": strategy_type,
            **strategy_defaults,
            "take_profit_threshold": 0.05,
            "add_sizing_mode": "quantity",
            "quantity_per_add": 100,
            "amount_per_add": round(latest_close * 100, 2),
            "initial_cash": round(max(100_000, highest_close * 100 * 10 * 1.1), 2),
            **trading_fees,
        },
        "trading_fee_source": "user" if customized_fees else "system",
    }


def dip_buy_backtest_coverage(symbol: str, *, user=None) -> dict:
    return _down_add_backtest_coverage(symbol, strategy_type=DAILY_DROP_STRATEGY, user=user)


def position_loss_backtest_coverage(symbol: str, *, user=None) -> dict:
    return _down_add_backtest_coverage(symbol, strategy_type=POSITION_LOSS_STRATEGY, user=user)


def drawdown_buy_backtest_coverage(symbol: str, *, user=None) -> dict:
    return _down_add_backtest_coverage(symbol, strategy_type=DRAWDOWN_BUY_STRATEGY, user=user)


def _execute_down_add_backtest(params: dict, *, strategy_type: str, user=None) -> dict:
    trading_fees, customized_fees = user_trading_fee_decimals(user)
    job, metadata = dataset_coverage(params["symbol"])
    _, actual_start, actual_end = _coverage_dates(job, metadata)
    if params["start"] < actual_start or params["end"] > actual_end:
        raise MarketDataNotReadyError(
            f"回测范围必须位于 {actual_start.isoformat()} 至 {actual_end.isoformat()}"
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
    result = run_dip_buy_backtest(
        bars,
        DipBuyBacktestConfig(
            strategy_type=strategy_type,
            drop_threshold=params["drop_threshold"],
            drawdown_threshold=params["drawdown_threshold"],
            position_loss_threshold=params["position_loss_threshold"],
            take_profit_threshold=params["take_profit_threshold"],
            quantity_per_add=params.get("quantity_per_add"),
            initial_cash=params["initial_cash"],
            commission_rate=trading_fees["commission_rate"],
            min_commission=trading_fees["min_commission"],
            stamp_duty_rate=trading_fees["stamp_duty_rate"],
            slippage_rate=trading_fees["slippage_rate"],
            amount_per_add=params.get("amount_per_add"),
        ),
    )
    position_loss_strategy = strategy_type == POSITION_LOSS_STRATEGY
    drawdown_strategy = strategy_type == DRAWDOWN_BUY_STRATEGY
    if position_loss_strategy:
        timing_warning = (
            "首个交易日开盘建立基础持仓；持仓亏损和清仓信号在收盘生成，统一在下一交易日开盘执行。"
        )
    elif drawdown_strategy:
        timing_warning = "回撤档位和清仓信号均以日收盘确认，统一在下一交易日开盘执行。"
    else:
        timing_warning = "当日收盘生成信号，统一在下一交易日开盘执行，避免使用同一收盘价回填成交。"
    warnings = [
        timing_warning,
        "历史行情为未复权数据，分红、送转和除权可能影响跨期结果。",
        "本次费用由当前账号交易费用设置统一提供，仅用于回测，不代表券商实际结算结果。",
    ]
    if result["metrics"]["skipped_add_count"]:
        warnings.append(
            "部分加仓信号因现金不足或固定金额不足以买入一手而被跳过，请检查资金与加仓方式。"
        )
    metrics = result["metrics"]
    if metrics.get("capital_return") is None:
        warnings.append(
            "本次实际动用资金过少，资金收益率的分母不足以支撑有意义的比率，已不予展示；"
            "请改看总收益与资金周转值。"
        )
    average_exposure = metrics.get("average_exposure")
    if average_exposure is not None and average_exposure < 0.2:
        warnings.append(
            f"策略平均持仓敞口仅 {average_exposure * 100:.1f}%，大部分资金处于闲置状态；"
            "总收益率与最大回撤都会被闲置现金稀释，与满仓买入持有直接比较并不对等。"
        )
    if result["pending_signal"]:
        signal_name = "清仓" if result["pending_signal"] == "liquidate" else "加仓"
        warnings.append(f"最后一个交易日产生{signal_name}信号，但区间内没有下一交易日可执行。")
    if result["trades_truncated"]:
        warnings.append("成交明细超过 2000 条，接口仅返回前 2000 条，统计仍包含全部成交。")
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
        "execution_assumption": (
            "首日开盘建仓；净持仓亏损按累计档位在收盘触发，下一交易日开盘加仓；浮盈按预计净清仓额计算"
            if position_loss_strategy
            else (
                "收盘价相对本轮最高收盘价按累计档位触发，下一交易日开盘买入；累计净收益按预计净清仓额计算"
                if drawdown_strategy
                else "日收盘生成信号，下一交易日开盘成交；浮盈按预计净清仓额计算"
            )
        ),
        "data_adjustment": (metadata.get("coverage") or {}).get("adjustment", "未复权"),
        "trading_fees": {field: float(value) for field, value in trading_fees.items()},
        "trading_fee_source": "user" if customized_fees else "system",
        "warnings": warnings,
        **result,
    }


def execute_dip_buy_backtest(params: dict, *, user=None) -> dict:
    return _execute_down_add_backtest(params, strategy_type=DAILY_DROP_STRATEGY, user=user)


def execute_position_loss_backtest(params: dict, *, user=None) -> dict:
    return _execute_down_add_backtest(params, strategy_type=POSITION_LOSS_STRATEGY, user=user)


def execute_drawdown_buy_backtest(params: dict, *, user=None) -> dict:
    return _execute_down_add_backtest(params, strategy_type=DRAWDOWN_BUY_STRATEGY, user=user)
