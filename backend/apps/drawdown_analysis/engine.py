"""逐日回撤与目标收益交易日的纯计算引擎。"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from statistics import median

ZERO = Decimal("0")
ONE = Decimal("1")


class DrawdownAnalysisError(ValueError):
    """行情或参数无法形成有效的回撤收益分析。"""


@dataclass(frozen=True)
class DrawdownAnalysisConfig:
    drawdown_threshold: Decimal
    target_return: Decimal


class _RangeMaximumTree:
    """按时间查询第一个达到目标收盘价的位置。"""

    def __init__(self, values: list[Decimal]) -> None:
        size = 1
        while size < len(values):
            size *= 2
        self.length = len(values)
        self.size = size
        self.tree = [ZERO] * (size * 2)
        for index, value in enumerate(values):
            self.tree[size + index] = value
        for index in range(size - 1, 0, -1):
            self.tree[index] = max(self.tree[index * 2], self.tree[index * 2 + 1])

    def first_at_least(self, start: int, target: Decimal) -> int | None:
        if start >= self.length:
            return None

        def search(node: int, left: int, right: int) -> int | None:
            if right <= start or self.tree[node] < target:
                return None
            if right - left == 1:
                return left if left < self.length else None
            middle = (left + right) // 2
            found = search(node * 2, left, middle)
            return found if found is not None else search(node * 2 + 1, middle, right)

        return search(1, 0, self.size)


def _decimal(value: object, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except Exception as exc:
        raise DrawdownAnalysisError(f"K 线 {field} 不是有效数值") from exc
    if not result.is_finite():
        raise DrawdownAnalysisError(f"K 线 {field} 不是有限数值")
    return result


def _number(value: Decimal) -> float:
    result = float(value)
    if not isfinite(result):
        raise DrawdownAnalysisError("分析结果超出可表示范围")
    return result


def _validate_bars(bars: list[dict]) -> list[dict]:
    if len(bars) < 2:
        raise DrawdownAnalysisError("分析区间至少需要 2 根日 K 线")
    normalized = []
    previous_time = None
    for bar in bars:
        try:
            timestamp = int(bar["time"])
            prices = {key: _decimal(bar[key], key) for key in ("open", "high", "low", "close")}
        except KeyError as exc:
            raise DrawdownAnalysisError(f"K 线缺少字段: {exc.args[0]}") from exc
        except (TypeError, ValueError) as exc:
            raise DrawdownAnalysisError("K 线时间不是有效整数") from exc
        if previous_time is not None and timestamp <= previous_time:
            raise DrawdownAnalysisError("K 线时间必须严格递增")
        previous_time = timestamp
        if min(prices.values()) <= ZERO:
            raise DrawdownAnalysisError("K 线价格必须大于 0")
        if prices["high"] < max(prices["open"], prices["close"], prices["low"]):
            raise DrawdownAnalysisError("K 线最高价小于开盘、收盘或最低价")
        if prices["low"] > min(prices["open"], prices["close"], prices["high"]):
            raise DrawdownAnalysisError("K 线最低价大于开盘、收盘或最高价")
        normalized.append({"time": timestamp, **prices})
    return normalized


def _validate_config(config: DrawdownAnalysisConfig) -> None:
    if not ZERO < config.drawdown_threshold < ONE:
        raise DrawdownAnalysisError("回撤阈值必须大于 0 且小于 100%")
    if not ZERO < config.target_return <= Decimal("2"):
        raise DrawdownAnalysisError("目标收益率必须大于 0 且不超过 200%")


def run_drawdown_analysis(bars: list[dict], config: DrawdownAnalysisConfig) -> dict:
    """逐日计算回撤，并为每个达标日期查找首次目标收益收盘日。"""

    _validate_config(config)
    normalized = _validate_bars(bars)
    peak_close = normalized[0]["close"]
    peak_time = normalized[0]["time"]
    max_drawdown = ZERO
    max_drawdown_time = normalized[0]["time"]
    daily_points = []

    for bar in normalized:
        if bar["close"] > peak_close:
            peak_close = bar["close"]
            peak_time = bar["time"]
        current_drawdown = (peak_close - bar["close"]) / peak_close
        if current_drawdown > max_drawdown:
            max_drawdown = current_drawdown
            max_drawdown_time = bar["time"]
        daily_points.append(
            {
                "time": bar["time"],
                "close": _number(bar["close"]),
                "peak_time": peak_time,
                "peak_close": _number(peak_close),
                "current_drawdown": _number(current_drawdown),
                "max_drawdown_to_date": _number(max_drawdown),
                "is_buy_point": current_drawdown >= config.drawdown_threshold,
            }
        )

    closes = [bar["close"] for bar in normalized]
    target_tree = _RangeMaximumTree(closes)
    buy_points = []
    reached_days = []
    for index, point in enumerate(daily_points):
        if not point["is_buy_point"]:
            continue
        buy_price = closes[index]
        target_price = buy_price * (ONE + config.target_return)
        target_index = target_tree.first_at_least(index + 1, target_price)
        trading_days = target_index - index if target_index is not None else None
        if trading_days is not None:
            reached_days.append(trading_days)
        buy_points.append(
            {
                "time": point["time"],
                "buy_price": _number(buy_price),
                "peak_time": point["peak_time"],
                "peak_close": point["peak_close"],
                "drawdown": point["current_drawdown"],
                "target_price": _number(target_price),
                "target_reached": target_index is not None,
                "target_time": normalized[target_index]["time"] if target_index is not None else None,
                "target_close": _number(closes[target_index]) if target_index is not None else None,
                "trading_days_to_target": trading_days,
                "observed_trading_days": (
                    trading_days if trading_days is not None else len(normalized) - index - 1
                ),
            }
        )

    buy_point_count = len(buy_points)
    reached_count = len(reached_days)
    # 尚未达标的买点全部是右删失样本：它们只是观察窗口不够长，并不等于"失败"。
    # 观察时长已超过历史最长达标用时的，才有依据判定为未达标；其余按"观察中"
    # 单独统计，避免 target_reached_rate 被系统性低估。
    longest_reached = max(reached_days) if reached_days else 0
    censored_count = sum(
        1
        for point in buy_points
        if not point["target_reached"] and point["observed_trading_days"] < longest_reached
    )
    resolved_count = buy_point_count - censored_count
    return {
        "drawdown_threshold": _number(config.drawdown_threshold),
        "target_return": _number(config.target_return),
        "daily_points": daily_points,
        "buy_points": buy_points,
        "metrics": {
            "max_drawdown": _number(max_drawdown),
            "max_drawdown_time": max_drawdown_time,
            "buy_point_count": buy_point_count,
            "target_reached_count": reached_count,
            "target_unreached_count": buy_point_count - reached_count,
            "target_reached_rate": reached_count / buy_point_count if buy_point_count else 0.0,
            # 观察时长不足、无法判定成败的买点数。
            "censored_count": censored_count,
            # 排除观察时长不足的买点后的达标率；与上面的下界口径并列展示。
            "target_reached_rate_resolved": (
                reached_count / resolved_count if resolved_count else None
            ),
            "average_trading_days": (
                sum(reached_days) / reached_count if reached_count else None
            ),
            "median_trading_days": float(median(reached_days)) if reached_days else None,
            "min_trading_days": min(reached_days) if reached_days else None,
            "max_trading_days": max(reached_days) if reached_days else None,
        },
    }
