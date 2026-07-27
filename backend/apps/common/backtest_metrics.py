"""跨回测策略复用的资金周转指标计算。"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

ZERO = Decimal("0")
SHANGHAI = ZoneInfo("Asia/Shanghai")


# 资金周转值低于参考本金的该比例时，资金收益率的分母过小、比值不再可解释。
MEANINGFUL_TURNOVER_RATIO = Decimal("0.01")


@dataclass(frozen=True)
class CapitalTurnoverMetrics:
    """以逐笔买入本金和自然日持有时长计算的资金指标。"""

    # 各批买入成交额按持有自然日加权后除以回测总自然日。
    capital_turnover_value: Decimal
    # 回测总收益金额相对资金周转值的比例；分母过小无法解释时为 None。
    capital_return: Decimal | None


@dataclass
class _CapitalLot:
    """尚未卖出的买入本金批次。"""

    bought_on: date
    quantity: int
    unit_notional: Decimal


def _shanghai_date(timestamp: int) -> date:
    return datetime.fromtimestamp(timestamp, SHANGHAI).date()


def _inclusive_days(start: date, end: date) -> int:
    if end < start:
        raise ValueError("资金持有结束日期不能早于开始日期")
    return (end - start).days + 1


class CapitalTurnoverTracker:
    """按 FIFO 跟踪每笔买入本金的持有自然日。

    买入金额采用成交价乘以数量，不包含佣金；买入日和卖出日均计入持有日，
    因而同日买卖至少计一天。未卖出的批次在计算时持有到回测结束日。
    """

    def __init__(self) -> None:
        self._closed_notional_days = ZERO
        self._lots: deque[_CapitalLot] = deque()
        self._open_quantity = 0
        self._earliest_trade_on: date | None = None
        self._latest_trade_on: date | None = None

    def _record_trade_date(self, trade_on: date) -> None:
        if self._earliest_trade_on is None or trade_on < self._earliest_trade_on:
            self._earliest_trade_on = trade_on
        if self._latest_trade_on is None or trade_on > self._latest_trade_on:
            self._latest_trade_on = trade_on

    def record_buy(self, *, timestamp: int, notional: Decimal, quantity: int) -> None:
        if quantity <= 0:
            raise ValueError("买入数量必须大于 0")
        if notional <= ZERO:
            raise ValueError("买入成交额必须大于 0")
        bought_on = _shanghai_date(timestamp)
        self._lots.append(
            _CapitalLot(
                bought_on=bought_on,
                quantity=quantity,
                unit_notional=notional / quantity,
            )
        )
        self._open_quantity += quantity
        self._record_trade_date(bought_on)

    def record_sell(self, *, timestamp: int, quantity: int) -> None:
        if quantity <= 0:
            raise ValueError("卖出数量必须大于 0")
        if self._open_quantity < quantity:
            raise ValueError("卖出数量不能超过已记录买入数量")
        sold_on = _shanghai_date(timestamp)
        remaining = quantity
        for lot in self._lots:
            if remaining <= 0:
                break
            if sold_on < lot.bought_on:
                raise ValueError("卖出日期不能早于对应买入日期")
            remaining -= min(remaining, lot.quantity)

        remaining = quantity
        self._record_trade_date(sold_on)
        while remaining > 0:
            lot = self._lots[0]
            consumed = min(remaining, lot.quantity)
            held_days = _inclusive_days(lot.bought_on, sold_on)
            self._closed_notional_days += lot.unit_notional * consumed * held_days
            lot.quantity -= consumed
            remaining -= consumed
            if lot.quantity == 0:
                self._lots.popleft()
        self._open_quantity -= quantity

    def calculate(
        self,
        *,
        start_timestamp: int,
        end_timestamp: int,
        total_profit: Decimal,
        reference_capital: Decimal | None = None,
    ) -> CapitalTurnoverMetrics:
        """计算资金周转值与资金收益率。

        reference_capital 传入本次回测的初始本金口径时，会用它判断资金周转值
        是否大到足以支撑一个有意义的比率：策略若只短暂持有极小仓位、其余时间
        空仓，分母会塌缩到接近 0，此时 total_profit / capital_turnover_value
        会放大成 +228%、-208% 这类不可解释的数值。这种情况下返回 None，由调用
        方明确告知使用者该指标不适用，而不是给出一个看起来精确的错误数字。
        """

        start_on = _shanghai_date(start_timestamp)
        end_on = _shanghai_date(end_timestamp)
        total_days = _inclusive_days(start_on, end_on)
        if (
            self._earliest_trade_on is not None
            and self._latest_trade_on is not None
            and (self._earliest_trade_on < start_on or self._latest_trade_on > end_on)
        ):
            raise ValueError("成交日期必须位于回测日期范围内")
        notional_days = self._closed_notional_days
        for lot in self._lots:
            held_days = _inclusive_days(lot.bought_on, end_on)
            notional_days += lot.unit_notional * lot.quantity * held_days
        capital_turnover_value = notional_days / total_days
        return CapitalTurnoverMetrics(
            capital_turnover_value=capital_turnover_value,
            capital_return=_capital_return(
                capital_turnover_value=capital_turnover_value,
                total_profit=total_profit,
                reference_capital=reference_capital,
            ),
        )


def _capital_return(
    *,
    capital_turnover_value: Decimal,
    total_profit: Decimal,
    reference_capital: Decimal | None,
) -> Decimal | None:
    if capital_turnover_value <= ZERO:
        return None
    if (
        reference_capital is not None
        and reference_capital > ZERO
        and capital_turnover_value < reference_capital * MEANINGFUL_TURNOVER_RATIO
    ):
        return None
    return total_profit / capital_turnover_value
