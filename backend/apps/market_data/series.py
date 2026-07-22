"""把通达信分钟锚点转换为完整、可校验的 1 分钟收盘价量序列。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .instrument import Instrument

SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


class SeriesError(ValueError):
    """分钟锚点不满足完整交易日约束。"""


@dataclass(frozen=True)
class DayQuality:
    trade_date: str
    row_count: int
    anchor_count: int
    volume_lots: int
    zero_volume_bar_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def minute_end_times(trade_date: date) -> list[datetime]:
    """生成沪深市场完整交易日的 240 个分钟结束时间。"""

    morning_start = datetime.combine(trade_date, time(9, 31), SHANGHAI_TZ)
    afternoon_start = datetime.combine(trade_date, time(13, 1), SHANGHAI_TZ)
    morning = [morning_start + timedelta(minutes=index) for index in range(120)]
    afternoon = [afternoon_start + timedelta(minutes=index) for index in range(120)]
    return morning + afternoon


def scaled_price(raw_price: Any, instrument: Instrument) -> Decimal:
    """根据证券小数位恢复历史分钟接口的实际价格。"""

    try:
        return (Decimal(str(raw_price)) * instrument.price_scale).quantize(
            instrument.price_quant,
            rounding=ROUND_HALF_UP,
        )
    except Exception as exc:
        raise SeriesError(f"无效价格: {raw_price!r}") from exc


def anchors_to_rows(
    trade_date: date,
    anchors: Iterable[Mapping[str, Any]],
    instrument: Instrument,
) -> tuple[list[dict[str, Any]], DayQuality]:
    """把单日 240 个分钟锚点转换为带时区的标准记录。"""

    anchor_rows = list(anchors)
    if len(anchor_rows) != 240:
        raise SeriesError(f"{trade_date.isoformat()} 分钟锚点应为240条，实际为{len(anchor_rows)}条")
    rows = []
    total_volume = 0
    zero_volume_bar_count = 0
    for bar_time, anchor in zip(minute_end_times(trade_date), anchor_rows):
        close = scaled_price(anchor.get("price"), instrument)
        try:
            volume = int(anchor["vol"])
        except (KeyError, TypeError, ValueError) as exc:
            raise SeriesError(f"无效分钟成交量: {anchor!r}") from exc
        if close <= 0 or volume < 0:
            raise SeriesError(f"无效分钟锚点: {anchor!r}")
        total_volume += volume
        zero_volume_bar_count += int(volume == 0)
        rows.append(
            {
                "datetime": bar_time.isoformat(),
                "close": float(close),
                "volume_lots": volume,
                "volume_shares": volume * instrument.volume_unit,
            }
        )
    return rows, DayQuality(
        trade_date=trade_date.isoformat(),
        row_count=len(rows),
        anchor_count=len(anchor_rows),
        volume_lots=total_volume,
        zero_volume_bar_count=zero_volume_bar_count,
    )
