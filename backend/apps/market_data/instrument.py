"""证券代码、交易所与价格精度模型，复用分钟数据工具的数据口径。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal


class InstrumentError(ValueError):
    """证券代码无效或不在行情工具支持范围内。"""


class UnsupportedMarketError(InstrumentError):
    """证券所属市场不受当前数据源支持。"""


@dataclass(frozen=True)
class Instrument:
    code: str
    market: int
    exchange: str
    exchange_name: str
    name: str
    decimal_point: int
    volume_unit: int

    @property
    def qualified_symbol(self) -> str:
        return f"{self.code}.{self.exchange}"

    @property
    def price_scale(self) -> Decimal:
        return Decimal(10) ** (2 - self.decimal_point)

    @property
    def price_quant(self) -> Decimal:
        return Decimal(1).scaleb(-self.decimal_point)

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["qualified_symbol"] = self.qualified_symbol
        result["price_scale"] = float(self.price_scale)
        return result


def normalize_symbol(value: str) -> str:
    """校验并标准化六位证券代码。"""

    symbol = str(value).strip()
    if len(symbol) != 6 or not symbol.isdigit():
        raise InstrumentError("证券代码必须是六位数字，例如600519或000001")
    return symbol


def resolve_market(symbol: str, market_hint: str = "auto") -> tuple[int, str, str]:
    """根据代码前缀或显式提示解析通达信市场。"""

    code = normalize_symbol(symbol)
    hint = market_hint.lower()
    if hint not in {"auto", "sh", "sz"}:
        raise InstrumentError("市场参数只支持auto、sh或sz")
    if code.startswith(("92", "4", "8")):
        raise UnsupportedMarketError("当前通达信标准行情源不支持北交所920/4/8开头代码")
    if hint == "sh":
        return 1, "SH", "上海证券交易所"
    if hint == "sz":
        return 0, "SZ", "深圳证券交易所"
    if code[0] in {"5", "6", "9"}:
        return 1, "SH", "上海证券交易所"
    if code[0] in {"0", "1", "2", "3"}:
        return 0, "SZ", "深圳证券交易所"
    raise InstrumentError(f"无法从证券代码{code}识别沪深市场")
