"""固定价格网格回测纯计算引擎。"""

from __future__ import annotations

from bisect import bisect_right
from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from apps.common.backtest_metrics import CapitalTurnoverTracker

ZERO = Decimal("0")
ONE = Decimal("1")


class GridBacktestError(ValueError):
    """输入数据或策略参数无法形成有效回测。"""


@dataclass(frozen=True)
class GridBacktestConfig:
    lower_price: Decimal
    upper_price: Decimal
    grid_count: int
    quantity_per_grid: int
    initial_cash: Decimal
    commission_rate: Decimal
    min_commission: Decimal
    stamp_duty_rate: Decimal
    slippage_rate: Decimal


@dataclass
class InventoryLot:
    quantity: int
    unit_cost: Decimal


def _decimal(value: object, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except Exception as exc:
        raise GridBacktestError(f"K 线 {field} 不是有效数值") from exc
    if not result.is_finite():
        raise GridBacktestError(f"K 线 {field} 不是有限数值")
    return result


def _validate_bars(bars: list[dict]) -> list[dict]:
    if len(bars) < 2:
        raise GridBacktestError("回测区间至少需要 2 根 K 线")
    normalized = []
    previous_time = None
    for bar in bars:
        timestamp = int(bar["time"])
        if previous_time is not None and timestamp <= previous_time:
            raise GridBacktestError("K 线时间必须严格递增")
        previous_time = timestamp
        prices = {key: _decimal(bar[key], key) for key in ("open", "high", "low", "close")}
        if min(prices.values()) <= ZERO:
            raise GridBacktestError("K 线价格必须大于 0")
        if prices["high"] < max(prices["open"], prices["close"], prices["low"]):
            raise GridBacktestError("K 线最高价小于开盘、收盘或最低价")
        if prices["low"] > min(prices["open"], prices["close"], prices["high"]):
            raise GridBacktestError("K 线最低价大于开盘、收盘或最高价")
        normalized.append({"time": timestamp, **prices})
    return normalized


def _validate_config(config: GridBacktestConfig) -> None:
    if config.lower_price <= ZERO or config.upper_price <= config.lower_price:
        raise GridBacktestError("网格上界必须大于正数下界")
    if not 2 <= config.grid_count <= 50:
        raise GridBacktestError("网格数量必须在 2 到 50 之间")
    if config.quantity_per_grid < 100 or config.quantity_per_grid % 100:
        raise GridBacktestError("每格交易数量必须是 100 的正整数倍")
    if config.initial_cash <= ZERO:
        raise GridBacktestError("初始资金必须大于 0")
    for name, value in (
        ("佣金率", config.commission_rate),
        ("最低佣金", config.min_commission),
        ("印花税率", config.stamp_duty_rate),
        ("滑点率", config.slippage_rate),
    ):
        if value < ZERO:
            raise GridBacktestError(f"{name}不能小于 0")
    if config.commission_rate > Decimal("0.02") or config.stamp_duty_rate > Decimal("0.02"):
        raise GridBacktestError("佣金率和印花税率不能超过 2%")
    if config.slippage_rate > Decimal("0.1"):
        raise GridBacktestError("滑点率不能超过 10%")


def _number(value: Decimal) -> float:
    result = float(value)
    if not isfinite(result):
        raise GridBacktestError("回测结果超出可表示范围")
    return result


def _annualized_return(total_return: Decimal, first_time: int, last_time: int) -> Decimal:
    elapsed_days = max((last_time - first_time) / 86_400, 1.0)
    years = max(elapsed_days / 365.0, 1 / 365)
    base = 1.0 + float(total_return)
    if base <= 0:
        return Decimal("-1")
    return Decimal(str(base ** (1 / years) - 1))


def run_grid_backtest(
    bars: list[dict],
    config: GridBacktestConfig,
    *,
    max_trade_details: int = 2000,
) -> dict:
    """按确定性 K 线内路径运行等距价格网格，不访问数据库或外部服务。"""

    if max_trade_details < 0:
        raise GridBacktestError("成交明细上限不能小于 0")
    _validate_config(config)
    normalized_bars = _validate_bars(bars)
    first_bar = normalized_bars[0]
    first_close = first_bar["close"]
    if not config.lower_price < first_close < config.upper_price:
        raise GridBacktestError("首根收盘价必须严格位于网格上下界之间")

    grid_step = (config.upper_price - config.lower_price) / config.grid_count
    levels = [config.lower_price + grid_step * index for index in range(config.grid_count + 1)]
    grid_index = bisect_right(levels, first_close) - 1
    cash = config.initial_cash
    position = 0
    inventory: deque[InventoryLot] = deque()
    trade_details = []
    transaction_count = 0
    grid_trade_count = 0
    buy_count = 0
    sell_count = 0
    skipped_order_count = 0
    total_fees = ZERO
    turnover_notional = ZERO
    realized_pnl = ZERO
    capital_turnover_tracker = CapitalTurnoverTracker()
    current_position_cost = ZERO

    def commission(notional: Decimal) -> Decimal:
        if notional <= ZERO:
            return ZERO
        return max(config.min_commission, notional * config.commission_rate)

    def net_position_return(close_price: Decimal, cost_basis: Decimal) -> Decimal:
        if position == 0 or cost_basis <= ZERO:
            return ZERO
        execution_price = close_price * (ONE - config.slippage_rate)
        notional = execution_price * position
        exit_fees = commission(notional) + notional * config.stamp_duty_rate
        return (notional - exit_fees) / cost_basis - ONE

    def append_trade(
        *,
        timestamp: int,
        side: str,
        reason: str,
        grid_level: Decimal,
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
                "time": timestamp,
                "side": side,
                "reason": reason,
                "grid_level": _number(grid_level),
                "execution_price": _number(execution_price),
                "quantity": quantity,
                "notional": _number(notional),
                "commission": _number(commission_fee),
                "stamp_duty": _number(stamp_duty),
                "total_fee": _number(commission_fee + stamp_duty),
                "cash_after": _number(cash),
                "position_after": position,
                "realized_pnl": _number(trade_realized_pnl),
            }
        )

    def buy(timestamp: int, level: Decimal, reason: str) -> bool:
        nonlocal buy_count, cash, grid_trade_count, position, total_fees, transaction_count
        nonlocal current_position_cost, turnover_notional
        execution_price = level * (ONE + config.slippage_rate)
        notional = execution_price * config.quantity_per_grid
        commission_fee = commission(notional)
        total_cost = notional + commission_fee
        if total_cost > cash:
            return False
        cash -= total_cost
        position += config.quantity_per_grid
        inventory.append(InventoryLot(config.quantity_per_grid, total_cost / config.quantity_per_grid))
        capital_turnover_tracker.record_buy(
            timestamp=timestamp,
            notional=notional,
            quantity=config.quantity_per_grid,
        )
        current_position_cost += total_cost
        transaction_count += 1
        buy_count += 1
        if reason == "grid_buy":
            grid_trade_count += 1
        total_fees += commission_fee
        turnover_notional += notional
        append_trade(
            timestamp=timestamp,
            side="buy",
            reason=reason,
            grid_level=level,
            execution_price=execution_price,
            quantity=config.quantity_per_grid,
            notional=notional,
            commission_fee=commission_fee,
            stamp_duty=ZERO,
            trade_realized_pnl=ZERO,
        )
        return True

    def sell(timestamp: int, level: Decimal) -> bool:
        nonlocal cash, grid_trade_count, position, realized_pnl, sell_count, total_fees
        nonlocal current_position_cost, transaction_count, turnover_notional
        quantity = config.quantity_per_grid
        if position < quantity:
            return False
        execution_price = level * (ONE - config.slippage_rate)
        notional = execution_price * quantity
        commission_fee = commission(notional)
        stamp_duty = notional * config.stamp_duty_rate
        remaining = quantity
        cost_basis = ZERO
        while remaining:
            lot = inventory[0]
            consumed = min(remaining, lot.quantity)
            cost_basis += lot.unit_cost * consumed
            lot.quantity -= consumed
            remaining -= consumed
            if lot.quantity == 0:
                inventory.popleft()
        net_proceeds = notional - commission_fee - stamp_duty
        trade_realized_pnl = net_proceeds - cost_basis
        capital_turnover_tracker.record_sell(timestamp=timestamp, quantity=quantity)
        cash += net_proceeds
        position -= quantity
        current_position_cost -= cost_basis
        if position == 0:
            # Decimal 单价分摊可能留下极小尾差，完全清仓时强制归零。
            current_position_cost = ZERO
        realized_pnl += trade_realized_pnl
        transaction_count += 1
        grid_trade_count += 1
        sell_count += 1
        total_fees += commission_fee + stamp_duty
        turnover_notional += notional
        append_trade(
            timestamp=timestamp,
            side="sell",
            reason="grid_sell",
            grid_level=level,
            execution_price=execution_price,
            quantity=quantity,
            notional=notional,
            commission_fee=commission_fee,
            stamp_duty=stamp_duty,
            trade_realized_pnl=trade_realized_pnl,
        )
        return True

    initial_quantity = (config.grid_count - grid_index) * config.quantity_per_grid
    initial_execution_price = first_close * (ONE + config.slippage_rate)
    initial_notional = initial_execution_price * initial_quantity
    initial_commission = commission(initial_notional)
    if initial_notional + initial_commission > cash:
        required = initial_notional + initial_commission
        raise GridBacktestError(f"初始资金不足以建仓，至少需要 {required:.2f}")
    cash -= initial_notional + initial_commission
    position = initial_quantity
    inventory.append(
        InventoryLot(initial_quantity, (initial_notional + initial_commission) / initial_quantity)
    )
    capital_turnover_tracker.record_buy(
        timestamp=first_bar["time"],
        notional=initial_notional,
        quantity=initial_quantity,
    )
    current_position_cost = initial_notional + initial_commission
    transaction_count = 1
    buy_count = 1
    total_fees = initial_commission
    turnover_notional = initial_notional
    append_trade(
        timestamp=first_bar["time"],
        side="buy",
        reason="initial_position",
        grid_level=first_close,
        execution_price=initial_execution_price,
        quantity=initial_quantity,
        notional=initial_notional,
        commission_fee=initial_commission,
        stamp_duty=ZERO,
        trade_realized_pnl=ZERO,
    )

    equity_curve = []
    peak_equity = ZERO
    max_drawdown = ZERO

    def record_equity(bar: dict) -> None:
        nonlocal max_drawdown, peak_equity
        cost_basis = current_position_cost
        position_value = position * bar["close"]
        strategy_value = cash + position_value
        benchmark_value = config.initial_cash * bar["close"] / first_close
        peak_equity = max(peak_equity, strategy_value)
        if peak_equity > ZERO:
            drawdown = (peak_equity - strategy_value) / peak_equity
            max_drawdown = max(max_drawdown, drawdown)
        equity_curve.append(
            {
                "time": bar["time"],
                "close": _number(bar["close"]),
                "strategy_value": _number(strategy_value),
                "benchmark_value": _number(benchmark_value),
                "position": position,
                "position_value": _number(position_value),
                "cash": _number(cash),
                "position_pnl_ratio": _number(net_position_return(bar["close"], cost_basis)),
            }
        )

    record_equity(first_bar)
    previous_close = first_close
    for bar in normalized_bars[1:]:
        path = (
            [previous_close, bar["open"], bar["low"], bar["high"], bar["close"]]
            if bar["close"] >= bar["open"]
            else [previous_close, bar["open"], bar["high"], bar["low"], bar["close"]]
        )
        for start_price, end_price in zip(path, path[1:]):
            if end_price > start_price:
                while grid_index < config.grid_count:
                    boundary = levels[grid_index + 1]
                    if not (start_price < boundary <= end_price):
                        break
                    if not sell(bar["time"], boundary):
                        skipped_order_count += 1
                        break
                    grid_index += 1
            elif end_price < start_price:
                while grid_index > 0:
                    boundary = levels[grid_index]
                    if not (end_price <= boundary < start_price):
                        break
                    if not buy(bar["time"], boundary, "grid_buy"):
                        skipped_order_count += 1
                        break
                    grid_index -= 1
        record_equity(bar)
        previous_close = bar["close"]

    final_value = cash + position * normalized_bars[-1]["close"]
    total_return = final_value / config.initial_cash - ONE
    benchmark_return = normalized_bars[-1]["close"] / first_close - ONE
    remaining_cost = current_position_cost
    unrealized_pnl = position * normalized_bars[-1]["close"] - remaining_cost
    capital_turnover = capital_turnover_tracker.calculate(
        start_timestamp=normalized_bars[0]["time"],
        end_timestamp=normalized_bars[-1]["time"],
        total_profit=final_value - config.initial_cash,
    )
    return {
        "grid_levels": [_number(level) for level in levels],
        "equity_curve": equity_curve,
        "trades": trade_details,
        "trades_truncated": transaction_count > len(trade_details),
        "metrics": {
            "initial_cash": _number(config.initial_cash),
            "ending_cash": _number(cash),
            "ending_position": position,
            "final_value": _number(final_value),
            "total_return": _number(total_return),
            "capital_turnover_value": _number(capital_turnover.capital_turnover_value),
            "capital_return": _number(capital_turnover.capital_return),
            "annualized_return": _number(
                _annualized_return(total_return, normalized_bars[0]["time"], normalized_bars[-1]["time"])
            ),
            "max_drawdown": _number(max_drawdown),
            "benchmark_return": _number(benchmark_return),
            "excess_return": _number(total_return - benchmark_return),
            "realized_pnl": _number(realized_pnl),
            "unrealized_pnl": _number(unrealized_pnl),
            "total_fees": _number(total_fees),
            "turnover": _number(turnover_notional / config.initial_cash),
            "transaction_count": transaction_count,
            "grid_trade_count": grid_trade_count,
            "buy_count": buy_count,
            "sell_count": sell_count,
            "skipped_order_count": skipped_order_count,
            "initial_position": initial_quantity,
            "grid_step": _number(grid_step),
            "first_price": _number(first_close),
            "last_price": _number(normalized_bars[-1]["close"]),
        },
    }
