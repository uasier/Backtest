"""一买一卖动态委托循环网格回测纯计算引擎。

策略模型：以基准价为中心同时挂一笔买入、一笔卖出委托；任一笔成交后，
以成交委托价作为新基准重新挂出双向委托。委托间距支持固定价差（price）
和固定涨跌幅（percent）两种模式，单笔规模支持固定股数（quantity）和
固定金额（amount）两种模式。引擎不访问数据库或外部服务。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from apps.common.backtest_metrics import CapitalTurnoverTracker

ZERO = Decimal("0")
ONE = Decimal("1")
LOT_SIZE = 100


class GridBacktestError(ValueError):
    """输入数据或策略参数无法形成有效回测。"""


@dataclass(frozen=True)
class GridBacktestConfig:
    lower_price: Decimal
    upper_price: Decimal
    # 委托间距模式："price" 按固定价差挂单，"percent" 按固定涨跌幅挂单。
    grid_mode: str
    # price 模式下为价差（元）；percent 模式下为 0-1 之间的小数比例。
    grid_step: Decimal
    # 单笔规模模式："quantity" 固定股数，"amount" 固定金额。
    trade_mode: str
    quantity_per_trade: int | None
    amount_per_trade: Decimal | None
    initial_position: int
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
    if config.grid_mode not in ("price", "percent"):
        raise GridBacktestError("网格条件模式必须为价格模式 (price) 或涨幅模式 (percent)")
    if config.grid_mode == "price" and config.grid_step <= ZERO:
        raise GridBacktestError("价格模式下触发价差必须大于 0")
    if config.grid_mode == "percent" and not ZERO < config.grid_step <= ONE:
        raise GridBacktestError("涨幅模式下触发比例必须在 0% 至 100% 之间")
    if config.trade_mode not in ("quantity", "amount"):
        raise GridBacktestError("下单方式必须为按股数 (quantity) 或按金额 (amount)")
    if config.trade_mode == "quantity":
        quantity = config.quantity_per_trade
        if quantity is None or quantity < LOT_SIZE or quantity % LOT_SIZE:
            raise GridBacktestError("按股数下单时每次股数必须是 100 的正整数倍")
    if config.trade_mode == "amount":
        amount = config.amount_per_trade
        if amount is None or amount <= ZERO:
            raise GridBacktestError("按金额下单时每次交易金额必须大于 0")
    if config.initial_position < 0 or config.initial_position % LOT_SIZE:
        raise GridBacktestError("初始持仓必须是大于等于 0 且为 100 的整数倍")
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


class _GridSession:
    """单次回测的全部可变状态与交易规则。"""

    def __init__(self, bars: list[dict], config: GridBacktestConfig, max_trade_details: int):
        self.bars = bars
        self.config = config
        self.max_trade_details = max_trade_details

        first_bar = bars[0]
        self.first_close: Decimal = first_bar["close"]
        self.cash = config.initial_cash
        self.position = config.initial_position
        self.inventory: deque[InventoryLot] = deque()
        self.trade_details: list[dict] = []
        self.transaction_count = 0
        self.buy_count = 0
        self.sell_count = 0
        self.skipped_order_count = 0
        self.total_fees = ZERO
        self.turnover_notional = ZERO
        self.realized_pnl = ZERO
        self.current_position_cost = ZERO
        self.capital_turnover_tracker = CapitalTurnoverTracker()
        self.equity_curve: list[dict] = []
        self.peak_equity = ZERO
        self.max_drawdown = ZERO
        self.equity_sample_count = 0
        self.flat_sample_count = 0
        self.exposure_ratio_sum = ZERO

        # 初始持仓按首根收盘价确认成本，并计入资金占用统计。
        if self.position > 0:
            initial_cost = self.position * self.first_close
            self.inventory.append(InventoryLot(self.position, self.first_close))
            self.capital_turnover_tracker.record_buy(
                timestamp=first_bar["time"],
                notional=initial_cost,
                quantity=self.position,
            )
            self.current_position_cost = initial_cost

        # 策略与基准共用同一初始本金口径：现金加初始持仓市值。
        self.initial_portfolio_capital = config.initial_cash + self.position * self.first_close

        # 当前挂出的双向委托价；越出网格边界的方向不挂单。
        self.buy_order: Decimal | None = None
        self.sell_order: Decimal | None = None
        self._place_orders(self.first_close)

    # ---------- 委托管理 ----------

    def _order_targets(self, reference_price: Decimal) -> tuple[Decimal, Decimal]:
        if self.config.grid_mode == "price":
            return reference_price - self.config.grid_step, reference_price + self.config.grid_step
        return (
            reference_price * (ONE - self.config.grid_step),
            reference_price * (ONE + self.config.grid_step),
        )

    def _place_orders(self, reference_price: Decimal) -> None:
        buy_target, sell_target = self._order_targets(reference_price)
        self.buy_order = buy_target if buy_target >= self.config.lower_price else None
        self.sell_order = sell_target if sell_target <= self.config.upper_price else None

    # ---------- 费用与规模 ----------

    def _commission(self, notional: Decimal) -> Decimal:
        if notional <= ZERO:
            return ZERO
        return max(self.config.min_commission, notional * self.config.commission_rate)

    def _trade_quantity(self, target_price: Decimal, side: str) -> int:
        """返回该委托可成交的股数；按金额模式凑不足一手时返回 0 表示无法成交。"""

        if self.config.trade_mode == "quantity":
            return self.config.quantity_per_trade
        slippage = self.config.slippage_rate
        execution_price = target_price * (ONE + slippage if side == "buy" else ONE - slippage)
        if execution_price <= ZERO:
            return 0
        lots = int(self.config.amount_per_trade // (execution_price * LOT_SIZE))
        return lots * LOT_SIZE

    # ---------- 成交处理 ----------

    def _append_trade(
        self,
        *,
        timestamp: int,
        side: str,
        grid_level: Decimal,
        execution_price: Decimal,
        quantity: int,
        notional: Decimal,
        commission_fee: Decimal,
        stamp_duty: Decimal,
        trade_realized_pnl: Decimal,
    ) -> None:
        if len(self.trade_details) >= self.max_trade_details:
            return
        self.trade_details.append(
            {
                "time": timestamp,
                "side": side,
                "reason": "grid_buy" if side == "buy" else "grid_sell",
                "grid_level": _number(grid_level),
                "execution_price": _number(execution_price),
                "quantity": quantity,
                "notional": _number(notional),
                "commission": _number(commission_fee),
                "stamp_duty": _number(stamp_duty),
                "total_fee": _number(commission_fee + stamp_duty),
                "cash_after": _number(self.cash),
                "position_after": self.position,
                "realized_pnl": _number(trade_realized_pnl),
            }
        )

    def _buy(self, timestamp: int, level: Decimal) -> bool:
        quantity = self._trade_quantity(level, "buy")
        if quantity <= 0:
            return False
        execution_price = level * (ONE + self.config.slippage_rate)
        notional = execution_price * quantity
        commission_fee = self._commission(notional)
        total_cost = notional + commission_fee
        if total_cost > self.cash:
            return False
        self.cash -= total_cost
        self.position += quantity
        self.inventory.append(InventoryLot(quantity, total_cost / quantity))
        self.capital_turnover_tracker.record_buy(
            timestamp=timestamp,
            notional=notional,
            quantity=quantity,
        )
        self.current_position_cost += total_cost
        self.transaction_count += 1
        self.buy_count += 1
        self.total_fees += commission_fee
        self.turnover_notional += notional
        self._append_trade(
            timestamp=timestamp,
            side="buy",
            grid_level=level,
            execution_price=execution_price,
            quantity=quantity,
            notional=notional,
            commission_fee=commission_fee,
            stamp_duty=ZERO,
            trade_realized_pnl=ZERO,
        )
        return True

    def _sell(self, timestamp: int, level: Decimal) -> bool:
        quantity = self._trade_quantity(level, "sell")
        if quantity <= 0 or self.position < quantity:
            return False
        execution_price = level * (ONE - self.config.slippage_rate)
        notional = execution_price * quantity
        commission_fee = self._commission(notional)
        stamp_duty = notional * self.config.stamp_duty_rate
        remaining = quantity
        cost_basis = ZERO
        while remaining:
            lot = self.inventory[0]
            consumed = min(remaining, lot.quantity)
            cost_basis += lot.unit_cost * consumed
            lot.quantity -= consumed
            remaining -= consumed
            if lot.quantity == 0:
                self.inventory.popleft()
        net_proceeds = notional - commission_fee - stamp_duty
        trade_realized_pnl = net_proceeds - cost_basis
        self.capital_turnover_tracker.record_sell(timestamp=timestamp, quantity=quantity)
        self.cash += net_proceeds
        self.position -= quantity
        self.current_position_cost -= cost_basis
        if self.position == 0:
            # Decimal 单价分摊可能留下极小尾差，完全清仓时强制归零。
            self.current_position_cost = ZERO
        self.realized_pnl += trade_realized_pnl
        self.transaction_count += 1
        self.sell_count += 1
        self.total_fees += commission_fee + stamp_duty
        self.turnover_notional += notional
        self._append_trade(
            timestamp=timestamp,
            side="sell",
            grid_level=level,
            execution_price=execution_price,
            quantity=quantity,
            notional=notional,
            commission_fee=commission_fee,
            stamp_duty=stamp_duty,
            trade_realized_pnl=trade_realized_pnl,
        )
        return True

    # ---------- 行情驱动 ----------

    def _process_segment(self, timestamp: int, start_price: Decimal, end_price: Decimal) -> None:
        if end_price < start_price:
            # 价格向下移动，逐档触及买入委托；成交后以委托价为新基准重新挂单。
            while self.buy_order is not None and end_price <= self.buy_order < start_price:
                filled_level = self.buy_order
                if self._buy(timestamp, filled_level):
                    self._place_orders(filled_level)
                else:
                    self.skipped_order_count += 1
                    break
        elif end_price > start_price:
            # 价格向上移动，逐档触及卖出委托。
            while self.sell_order is not None and start_price < self.sell_order <= end_price:
                filled_level = self.sell_order
                if self._sell(timestamp, filled_level):
                    self._place_orders(filled_level)
                else:
                    self.skipped_order_count += 1
                    break

    def _net_position_return(self, close_price: Decimal) -> Decimal:
        """按当前收盘价立即清仓（含滑点与卖出费用）相对持仓成本的净收益率。"""

        if self.position == 0 or self.current_position_cost <= ZERO:
            return ZERO
        execution_price = close_price * (ONE - self.config.slippage_rate)
        notional = execution_price * self.position
        exit_fees = self._commission(notional) + notional * self.config.stamp_duty_rate
        return (notional - exit_fees) / self.current_position_cost - ONE

    def _record_equity(self, bar: dict) -> None:
        position_value = self.position * bar["close"]
        strategy_value = self.cash + position_value
        benchmark_value = self.initial_portfolio_capital * bar["close"] / self.first_close
        # 统计敞口：空仓的 K 线数与逐根仓位占比之和，用于说明收益是在多大
        # 实际投入下取得的（策略长期空仓时总收益率会被闲置现金稀释）。
        self.equity_sample_count += 1
        if self.position == 0:
            self.flat_sample_count += 1
        if strategy_value > ZERO:
            self.exposure_ratio_sum += position_value / strategy_value
        self.peak_equity = max(self.peak_equity, strategy_value)
        if self.peak_equity > ZERO:
            drawdown = (self.peak_equity - strategy_value) / self.peak_equity
            self.max_drawdown = max(self.max_drawdown, drawdown)
        self.equity_curve.append(
            {
                "time": bar["time"],
                "close": _number(bar["close"]),
                "strategy_value": _number(strategy_value),
                "benchmark_value": _number(benchmark_value),
                "position": self.position,
                "position_value": _number(position_value),
                "cash": _number(self.cash),
                "position_pnl_ratio": _number(self._net_position_return(bar["close"])),
            }
        )

    def run(self) -> dict:
        first_bar = self.bars[0]
        self._record_equity(first_bar)
        previous_close = self.first_close

        for bar in self.bars[1:]:
            # K 线内真实路径不可知：阳线按开→低→高→收、阴线按开→高→低→收近似。
            path = (
                [previous_close, bar["open"], bar["low"], bar["high"], bar["close"]]
                if bar["close"] >= bar["open"]
                else [previous_close, bar["open"], bar["high"], bar["low"], bar["close"]]
            )
            for start_price, end_price in zip(path, path[1:]):
                self._process_segment(bar["time"], start_price, end_price)
            self._record_equity(bar)
            previous_close = bar["close"]

        last_bar = self.bars[-1]
        final_value = self.cash + self.position * last_bar["close"]
        total_return = final_value / self.initial_portfolio_capital - ONE
        benchmark_return = last_bar["close"] / self.first_close - ONE
        unrealized_pnl = self.position * last_bar["close"] - self.current_position_cost
        capital_turnover = self.capital_turnover_tracker.calculate(
            start_timestamp=first_bar["time"],
            end_timestamp=last_bar["time"],
            total_profit=final_value - self.initial_portfolio_capital,
            reference_capital=self.initial_portfolio_capital,
        )
        samples = self.equity_sample_count or 1
        return {
            "open_orders": {
                "buy": None if self.buy_order is None else _number(self.buy_order),
                "sell": None if self.sell_order is None else _number(self.sell_order),
            },
            "equity_curve": self.equity_curve,
            "trades": self.trade_details,
            "trades_truncated": self.transaction_count > len(self.trade_details),
            "metrics": {
                "initial_cash": _number(self.config.initial_cash),
                "ending_cash": _number(self.cash),
                "ending_position": self.position,
                "final_value": _number(final_value),
                "total_return": _number(total_return),
                "capital_turnover_value": _number(capital_turnover.capital_turnover_value),
                "capital_return": (
                    None
                    if capital_turnover.capital_return is None
                    else _number(capital_turnover.capital_return)
                ),
                "average_exposure": _number(self.exposure_ratio_sum / samples),
                "flat_bar_ratio": _number(Decimal(self.flat_sample_count) / Decimal(samples)),
                "annualized_return": _number(
                    _annualized_return(total_return, first_bar["time"], last_bar["time"])
                ),
                "max_drawdown": _number(self.max_drawdown),
                "benchmark_return": _number(benchmark_return),
                "excess_return": _number(total_return - benchmark_return),
                "realized_pnl": _number(self.realized_pnl),
                "unrealized_pnl": _number(unrealized_pnl),
                "total_fees": _number(self.total_fees),
                "turnover": _number(self.turnover_notional / self.initial_portfolio_capital),
                "transaction_count": self.transaction_count,
                "grid_trade_count": self.buy_count + self.sell_count,
                "buy_count": self.buy_count,
                "sell_count": self.sell_count,
                "skipped_order_count": self.skipped_order_count,
                "initial_position": self.config.initial_position,
                "first_price": _number(self.first_close),
                "last_price": _number(last_bar["close"]),
            },
        }


def run_grid_backtest(
    bars: list[dict],
    config: GridBacktestConfig,
    *,
    max_trade_details: int = 2000,
) -> dict:
    """运行一买一卖动态委托循环网格回测。"""

    if max_trade_details < 0:
        raise GridBacktestError("成交明细上限不能小于 0")
    _validate_config(config)
    normalized_bars = _validate_bars(bars)
    first_close = normalized_bars[0]["close"]
    if not config.lower_price <= first_close <= config.upper_price:
        raise GridBacktestError("首根收盘价必须位于网格上下界之间")
    return _GridSession(normalized_bars, config, max_trade_details).run()
