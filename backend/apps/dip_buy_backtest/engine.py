"""下跌档位买入、整体浮盈清仓的纯计算回测引擎。"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from apps.common.backtest_metrics import CapitalTurnoverTracker

ZERO = Decimal("0")
ONE = Decimal("1")
DAILY_DROP_STRATEGY = "daily_drop"
POSITION_LOSS_STRATEGY = "position_loss"
DRAWDOWN_BUY_STRATEGY = "drawdown"
STRATEGY_TYPES = (DAILY_DROP_STRATEGY, POSITION_LOSS_STRATEGY, DRAWDOWN_BUY_STRATEGY)


class DipBuyBacktestError(ValueError):
    """行情或策略参数无法形成有效回测。"""


@dataclass(frozen=True)
class DipBuyBacktestConfig:
    strategy_type: str
    drop_threshold: Decimal
    drawdown_threshold: Decimal
    position_loss_threshold: Decimal
    take_profit_threshold: Decimal
    quantity_per_add: int | None
    initial_cash: Decimal
    commission_rate: Decimal
    min_commission: Decimal
    stamp_duty_rate: Decimal
    slippage_rate: Decimal
    amount_per_add: Decimal | None = None


def _decimal(value: object, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except Exception as exc:
        raise DipBuyBacktestError(f"K 线 {field} 不是有效数值") from exc
    if not result.is_finite():
        raise DipBuyBacktestError(f"K 线 {field} 不是有限数值")
    return result


def _validate_bars(bars: list[dict]) -> list[dict]:
    if len(bars) < 3:
        raise DipBuyBacktestError("回测区间至少需要 3 根日 K 线")
    normalized = []
    previous_time = None
    for bar in bars:
        try:
            timestamp = int(bar["time"])
            prices = {key: _decimal(bar[key], key) for key in ("open", "high", "low", "close")}
        except KeyError as exc:
            raise DipBuyBacktestError(f"K 线缺少字段: {exc.args[0]}") from exc
        except (TypeError, ValueError) as exc:
            raise DipBuyBacktestError("K 线时间不是有效整数") from exc
        if previous_time is not None and timestamp <= previous_time:
            raise DipBuyBacktestError("K 线时间必须严格递增")
        previous_time = timestamp
        if min(prices.values()) <= ZERO:
            raise DipBuyBacktestError("K 线价格必须大于 0")
        if prices["high"] < max(prices["open"], prices["close"], prices["low"]):
            raise DipBuyBacktestError("K 线最高价小于开盘、收盘或最低价")
        if prices["low"] > min(prices["open"], prices["close"], prices["high"]):
            raise DipBuyBacktestError("K 线最低价大于开盘、收盘或最高价")
        normalized.append({"time": timestamp, **prices})
    return normalized


def _validate_config(config: DipBuyBacktestConfig) -> None:
    if config.strategy_type not in STRATEGY_TYPES:
        raise DipBuyBacktestError("加仓策略类型无效")
    if not ZERO < config.drop_threshold <= Decimal("0.5"):
        raise DipBuyBacktestError("日跌幅阈值必须大于 0 且不超过 50%")
    if not ZERO < config.drawdown_threshold <= Decimal("0.5"):
        raise DipBuyBacktestError("回撤买入档位必须大于 0 且不超过 50%")
    if not ZERO < config.position_loss_threshold <= Decimal("0.5"):
        raise DipBuyBacktestError("持仓亏损阈值必须大于 0 且不超过 50%")
    if not ZERO < config.take_profit_threshold <= Decimal("2"):
        raise DipBuyBacktestError("浮盈清仓阈值必须大于 0 且不超过 200%")
    quantity_mode = config.quantity_per_add is not None
    amount_mode = config.amount_per_add is not None
    if quantity_mode == amount_mode:
        raise DipBuyBacktestError("每次加仓数量与每次加仓金额必须且只能设置一个")
    if quantity_mode and (
        config.quantity_per_add < 100 or config.quantity_per_add % 100
    ):
        raise DipBuyBacktestError("每次加仓数量必须是 100 的正整数倍")
    if amount_mode and config.amount_per_add <= ZERO:
        raise DipBuyBacktestError("每次加仓金额必须大于 0")
    if config.initial_cash <= ZERO:
        raise DipBuyBacktestError("初始资金必须大于 0")
    for name, value in (
        ("佣金率", config.commission_rate),
        ("最低佣金", config.min_commission),
        ("印花税率", config.stamp_duty_rate),
        ("滑点率", config.slippage_rate),
    ):
        if value < ZERO:
            raise DipBuyBacktestError(f"{name}不能小于 0")
    if config.commission_rate > Decimal("0.02") or config.stamp_duty_rate > Decimal("0.02"):
        raise DipBuyBacktestError("佣金率和印花税率不能超过 2%")
    if config.slippage_rate > Decimal("0.1"):
        raise DipBuyBacktestError("滑点率不能超过 10%")


def _number(value: Decimal) -> float:
    result = float(value)
    if not isfinite(result):
        raise DipBuyBacktestError("回测结果超出可表示范围")
    return result


def _annualized_return(total_return: Decimal, first_time: int, last_time: int) -> Decimal:
    elapsed_days = max((last_time - first_time) / 86_400, 1.0)
    years = max(elapsed_days / 365.0, 1 / 365)
    base = 1.0 + float(total_return)
    if base <= 0:
        return Decimal("-1")
    return Decimal(str(base ** (1 / years) - 1))


def run_dip_buy_backtest(
    bars: list[dict],
    config: DipBuyBacktestConfig,
    *,
    max_trade_details: int = 2000,
) -> dict:
    """在日收盘生成信号并在下一交易日开盘成交。"""

    if max_trade_details < 0:
        raise DipBuyBacktestError("成交明细上限不能小于 0")
    _validate_config(config)
    normalized_bars = _validate_bars(bars)
    cash = config.initial_cash
    position = 0
    position_cost = ZERO
    pending_signal: dict | None = None
    trade_details = []
    transaction_count = 0
    executed_add_count = 0
    initial_position_count = 0
    liquidation_count = 0
    add_signal_count = 0
    take_profit_signal_count = 0
    skipped_add_count = 0
    total_fees = ZERO
    turnover_notional = ZERO
    realized_pnl = ZERO
    max_position = 0
    equity_curve = []
    # 敞口统计：空仓 K 线数与逐根仓位占比之和，用于说明收益是在多大实际投入下取得的。
    equity_sample_count = 0
    flat_sample_count = 0
    exposure_ratio_sum = ZERO
    peak_equity = ZERO
    max_drawdown = ZERO
    next_position_loss_level = config.position_loss_threshold
    next_drawdown_level = config.drawdown_threshold
    drawdown_peak_close = ZERO
    current_price_drawdown = ZERO
    capital_turnover_tracker = CapitalTurnoverTracker()

    def commission(notional: Decimal) -> Decimal:
        if notional <= ZERO:
            return ZERO
        return max(config.min_commission, notional * config.commission_rate)

    def net_liquidation(close_price: Decimal) -> tuple[Decimal, Decimal, Decimal]:
        if position == 0:
            return ZERO, ZERO, ZERO
        execution_price = close_price * (ONE - config.slippage_rate)
        notional = execution_price * position
        exit_fee = commission(notional) + notional * config.stamp_duty_rate
        net_value = notional - exit_fee
        floating_return = net_value / position_cost - ONE if position_cost > ZERO else ZERO
        return net_value, floating_return, exit_fee

    def add_quantity(execution_price: Decimal) -> int:
        if config.quantity_per_add is not None:
            return config.quantity_per_add
        if config.amount_per_add is None:
            return 0
        return int(config.amount_per_add // (execution_price * 100)) * 100

    def append_trade(
        *,
        bar: dict,
        signal: dict,
        side: str,
        reason: str,
        execution_price: Decimal,
        quantity: int,
        notional: Decimal,
        commission_fee: Decimal,
        stamp_duty: Decimal,
        trade_realized_pnl: Decimal,
    ) -> None:
        if len(trade_details) >= max_trade_details:
            return
        trade_details.append(
            {
                "time": bar["time"],
                "signal_time": signal["time"],
                "side": side,
                "reason": reason,
                "signal_rate": _number(signal["rate"]),
                "execution_price": _number(execution_price),
                "quantity": quantity,
                "notional": _number(notional),
                "commission": _number(commission_fee),
                "stamp_duty": _number(stamp_duty),
                "total_fee": _number(commission_fee + stamp_duty),
                "cash_after": _number(cash),
                "position_after": position,
                "position_cost_after": _number(position_cost),
                "realized_pnl": _number(trade_realized_pnl),
            }
        )

    def execute_add(bar: dict, signal: dict) -> bool:
        nonlocal cash, executed_add_count, initial_position_count, max_position, position
        nonlocal position_cost
        nonlocal total_fees, transaction_count, turnover_notional
        execution_price = bar["open"] * (ONE + config.slippage_rate)
        quantity = add_quantity(execution_price)
        if quantity < 100:
            return False
        notional = execution_price * quantity
        commission_fee = commission(notional)
        total_cost = notional + commission_fee
        if total_cost > cash:
            return False
        cash -= total_cost
        position += quantity
        position_cost += total_cost
        capital_turnover_tracker.record_buy(
            timestamp=bar["time"],
            notional=notional,
            quantity=quantity,
        )
        transaction_count += 1
        if signal["reason"] == "initial_position":
            initial_position_count += 1
        else:
            executed_add_count += 1
        max_position = max(max_position, position)
        total_fees += commission_fee
        turnover_notional += notional
        append_trade(
            bar=bar,
            signal=signal,
            side="buy",
            reason=signal["reason"],
            execution_price=execution_price,
            quantity=quantity,
            notional=notional,
            commission_fee=commission_fee,
            stamp_duty=ZERO,
            trade_realized_pnl=ZERO,
        )
        return True

    def execute_liquidation(bar: dict, signal: dict) -> None:
        nonlocal cash, liquidation_count, position, position_cost, realized_pnl
        nonlocal drawdown_peak_close, next_drawdown_level, next_position_loss_level
        nonlocal total_fees, transaction_count, turnover_notional
        quantity = position
        execution_price = bar["open"] * (ONE - config.slippage_rate)
        notional = execution_price * quantity
        commission_fee = commission(notional)
        stamp_duty = notional * config.stamp_duty_rate
        net_proceeds = notional - commission_fee - stamp_duty
        trade_realized_pnl = net_proceeds - position_cost
        capital_turnover_tracker.record_sell(timestamp=bar["time"], quantity=quantity)
        cash += net_proceeds
        position = 0
        position_cost = ZERO
        next_position_loss_level = config.position_loss_threshold
        drawdown_peak_close = ZERO
        next_drawdown_level = config.drawdown_threshold
        realized_pnl += trade_realized_pnl
        transaction_count += 1
        liquidation_count += 1
        total_fees += commission_fee + stamp_duty
        turnover_notional += notional
        append_trade(
            bar=bar,
            signal=signal,
            side="sell",
            reason="take_profit_liquidation",
            execution_price=execution_price,
            quantity=quantity,
            notional=notional,
            commission_fee=commission_fee,
            stamp_duty=stamp_duty,
            trade_realized_pnl=trade_realized_pnl,
        )

    first_bar = normalized_bars[0]
    first_close = first_bar["close"]
    if config.strategy_type == DRAWDOWN_BUY_STRATEGY:
        drawdown_peak_close = first_close
    if config.strategy_type == POSITION_LOSS_STRATEGY:
        initial_signal = {
            "type": "add",
            "time": first_bar["time"],
            "rate": ZERO,
            "reason": "initial_position",
        }
        if not execute_add(first_bar, initial_signal):
            execution_price = first_bar["open"] * (ONE + config.slippage_rate)
            quantity = add_quantity(execution_price)
            if quantity < 100:
                raise DipBuyBacktestError(
                    f"每次加仓金额不足以按当前价格买入 100 股/份，"
                    f"至少需要成交金额 {execution_price * 100:.2f}"
                )
            required = execution_price * quantity
            required += commission(required)
            raise DipBuyBacktestError(f"初始资金不足以建立持仓，至少需要 {required:.2f}")

    previous_close = None
    for bar in normalized_bars:
        if pending_signal is not None:
            if pending_signal["type"] == "liquidate" and position > 0:
                execute_liquidation(bar, pending_signal)
            elif pending_signal["type"] == "add" and not execute_add(bar, pending_signal):
                skipped_add_count += 1
            pending_signal = None

        net_value, floating_return, _ = net_liquidation(bar["close"])
        daily_return = bar["close"] / previous_close - ONE if previous_close is not None else ZERO
        current_price_drawdown = ZERO
        if config.strategy_type == DRAWDOWN_BUY_STRATEGY:
            if drawdown_peak_close <= ZERO or bar["close"] >= drawdown_peak_close:
                drawdown_peak_close = bar["close"]
                next_drawdown_level = config.drawdown_threshold
            current_price_drawdown = (drawdown_peak_close - bar["close"]) / drawdown_peak_close
        if position > 0 and floating_return >= config.take_profit_threshold:
            pending_signal = {
                "type": "liquidate",
                "time": bar["time"],
                "rate": floating_return,
            }
            take_profit_signal_count += 1
        elif (
            config.strategy_type == DAILY_DROP_STRATEGY
            and previous_close is not None
            and daily_return <= -config.drop_threshold
        ):
            pending_signal = {
                "type": "add",
                "time": bar["time"],
                "rate": daily_return,
                "reason": "daily_drop_add",
            }
            add_signal_count += 1
        elif config.strategy_type == DRAWDOWN_BUY_STRATEGY and current_price_drawdown >= next_drawdown_level:
            pending_signal = {
                "type": "add",
                "time": bar["time"],
                "rate": current_price_drawdown,
                "reason": "drawdown_add",
            }
            add_signal_count += 1
            next_drawdown_level += config.drawdown_threshold
        elif config.strategy_type == POSITION_LOSS_STRATEGY and position == 0:
            pending_signal = {
                "type": "add",
                "time": bar["time"],
                "rate": ZERO,
                "reason": "initial_position",
            }
        elif config.strategy_type == POSITION_LOSS_STRATEGY and floating_return <= -next_position_loss_level:
            pending_signal = {
                "type": "add",
                "time": bar["time"],
                "rate": floating_return,
                "reason": "position_loss_add",
            }
            add_signal_count += 1
            next_position_loss_level += config.position_loss_threshold

        position_value = position * bar["close"]
        strategy_value = cash + position_value
        benchmark_value = config.initial_cash * bar["close"] / first_close
        equity_sample_count += 1
        if position == 0:
            flat_sample_count += 1
        if strategy_value > ZERO:
            exposure_ratio_sum += position_value / strategy_value
        peak_equity = max(peak_equity, strategy_value)
        if peak_equity > ZERO:
            max_drawdown = max(max_drawdown, (peak_equity - strategy_value) / peak_equity)
        equity_curve.append(
            {
                "time": bar["time"],
                "close": _number(bar["close"]),
                "daily_return": _number(daily_return),
                "drawdown_peak_price": _number(drawdown_peak_close),
                "price_drawdown": _number(current_price_drawdown),
                "strategy_value": _number(strategy_value),
                "benchmark_value": _number(benchmark_value),
                "position": position,
                "position_value": _number(position_value),
                "cash": _number(cash),
                "position_pnl_ratio": _number(floating_return),
                "net_floating_return": _number(floating_return),
                "net_liquidation_value": _number(net_value),
            }
        )
        previous_close = bar["close"]

    last_bar = normalized_bars[-1]
    final_value = cash + position * last_bar["close"]
    total_return = final_value / config.initial_cash - ONE
    benchmark_return = last_bar["close"] / first_close - ONE
    _, current_net_floating_return, _ = net_liquidation(last_bar["close"])
    unrealized_pnl = position * last_bar["close"] - position_cost
    capital_turnover = capital_turnover_tracker.calculate(
        start_timestamp=normalized_bars[0]["time"],
        end_timestamp=normalized_bars[-1]["time"],
        total_profit=final_value - config.initial_cash,
        reference_capital=config.initial_cash,
    )
    equity_samples = equity_sample_count or 1
    return {
        "strategy_type": config.strategy_type,
        "add_sizing_mode": "quantity" if config.quantity_per_add is not None else "amount",
        "quantity_per_add": config.quantity_per_add,
        "amount_per_add": (
            _number(config.amount_per_add) if config.amount_per_add is not None else None
        ),
        "drawdown_threshold": _number(config.drawdown_threshold),
        "position_loss_threshold": _number(config.position_loss_threshold),
        "equity_curve": equity_curve,
        "trades": trade_details,
        "trades_truncated": transaction_count > len(trade_details),
        "pending_signal": pending_signal["type"] if pending_signal else None,
        "metrics": {
            "initial_cash": _number(config.initial_cash),
            "ending_cash": _number(cash),
            "ending_position": position,
            "position_cost": _number(position_cost),
            "average_cost": _number(position_cost / position) if position else 0.0,
            "current_net_floating_return": _number(current_net_floating_return),
            "current_price_drawdown": _number(current_price_drawdown),
            "drawdown_reference_price": _number(drawdown_peak_close),
            "final_value": _number(final_value),
            "total_return": _number(total_return),
            "capital_turnover_value": _number(capital_turnover.capital_turnover_value),
            "capital_return": (
                None
                if capital_turnover.capital_return is None
                else _number(capital_turnover.capital_return)
            ),
            "average_exposure": _number(exposure_ratio_sum / equity_samples),
            "flat_bar_ratio": _number(Decimal(flat_sample_count) / Decimal(equity_samples)),
            "annualized_return": _number(
                _annualized_return(
                    total_return,
                    normalized_bars[0]["time"],
                    normalized_bars[-1]["time"],
                )
            ),
            "max_drawdown": _number(max_drawdown),
            "benchmark_return": _number(benchmark_return),
            "excess_return": _number(total_return - benchmark_return),
            "realized_pnl": _number(realized_pnl),
            "unrealized_pnl": _number(unrealized_pnl),
            "total_fees": _number(total_fees),
            "turnover": _number(turnover_notional / config.initial_cash),
            "transaction_count": transaction_count,
            "add_signal_count": add_signal_count,
            "take_profit_signal_count": take_profit_signal_count,
            "executed_add_count": executed_add_count,
            "initial_position_count": initial_position_count,
            "liquidation_count": liquidation_count,
            "completed_cycle_count": liquidation_count,
            "skipped_add_count": skipped_add_count,
            "unexecuted_signal_count": 1 if pending_signal else 0,
            "max_position": max_position,
            "first_price": _number(first_close),
            "last_price": _number(last_bar["close"]),
        },
    }
