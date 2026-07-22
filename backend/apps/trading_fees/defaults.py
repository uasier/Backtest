"""交易费用的系统默认值与统一字段定义。"""

from decimal import Decimal

TRADING_FEE_FIELDS = (
    "commission_rate",
    "min_commission",
    "stamp_duty_rate",
    "slippage_rate",
)

DEFAULT_TRADING_FEES = {
    "commission_rate": Decimal("0.000300"),
    "min_commission": Decimal("5.00"),
    "stamp_duty_rate": Decimal("0.000500"),
    "slippage_rate": Decimal("0.000000"),
}
