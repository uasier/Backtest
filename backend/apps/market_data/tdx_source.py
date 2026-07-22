"""通达信公共行情节点访问与证券解析层。"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any

from pytdx.hq import TdxHq_API

from .instrument import Instrument, InstrumentError, normalize_symbol, resolve_market

DEFAULT_HOSTS = [
    ("上海电信主站Z1", "180.153.18.170", 7709),
    ("上海电信主站Z80", "180.153.18.172", 80),
    ("北京联通主站Z80", "202.108.253.139", 80),
    ("杭州电信主站J1", "60.191.117.167", 7709),
    ("杭州电信主站J2", "115.238.56.198", 7709),
    ("杭州电信主站J3", "218.75.126.9", 7709),
]


class TdxSourceError(RuntimeError):
    """行情节点连接或查询失败。"""


class TdxSource:
    """提供节点切换、证券解析、重试和分页查询。"""

    def __init__(
        self,
        hosts: Iterable[tuple[str, str, int]] | None = None,
        retries: int = 3,
        timeout: float = 3.0,
        host_offset: int = 0,
    ) -> None:
        host_list = list(hosts or DEFAULT_HOSTS)
        self.hosts = host_list[host_offset:] + host_list[:host_offset]
        self.retries = retries
        self.timeout = timeout
        self.api: TdxHq_API | None = None
        self.connected_host: tuple[str, str, int] | None = None

    def __enter__(self) -> TdxSource:
        self.connect()
        return self

    def __exit__(self, *_: Any) -> None:
        self.disconnect()

    def connect(self) -> None:
        """选择能返回稳定沪深日线的行情节点。"""

        self.disconnect()
        errors = []
        for name, ip, port in self.hosts:
            api = TdxHq_API(heartbeat=False, auto_retry=False, raise_exception=False)
            try:
                if not api.connect(ip, port, time_out=self.timeout):
                    errors.append(f"{name}: 连接失败")
                    continue
                probe = api.get_security_bars(9, 0, "000001", 0, 1)
                if not probe:
                    errors.append(f"{name}: 无沪深日线探针数据")
                    api.disconnect()
                    continue
                self.api = api
                self.connected_host = (name, ip, port)
                return
            except Exception as exc:
                errors.append(f"{name}: {type(exc).__name__}: {exc}")
                try:
                    api.disconnect()
                except Exception:
                    pass
        raise TdxSourceError("所有通达信行情节点均不可用: " + "; ".join(errors))

    def disconnect(self) -> None:
        """关闭当前连接。"""

        if self.api is not None:
            try:
                self.api.disconnect()
            finally:
                self.api = None
                self.connected_host = None

    def _rotate_failed_host(self) -> None:
        if self.connected_host is None:
            return
        try:
            index = self.hosts.index(self.connected_host)
        except ValueError:
            return
        self.hosts = self.hosts[index + 1 :] + self.hosts[: index + 1]

    def failover(self) -> None:
        """放弃当前节点，使下一次查询连接到其他候选节点。"""

        self._rotate_failed_host()
        self.disconnect()

    def _query(self, method: str, *args: Any, none_is_empty: bool = False) -> Any:
        """执行查询，失败时轮换节点并最多重试三次。"""

        errors = []
        for attempt in range(1, self.retries + 1):
            try:
                if self.api is None:
                    self.connect()
                assert self.api is not None
                result = getattr(self.api, method)(*args)
                if result is None:
                    if none_is_empty:
                        return []
                    raise TdxSourceError("接口返回None")
                if isinstance(result, (list, tuple)):
                    return list(result)
                return result
            except Exception as exc:
                errors.append(f"第{attempt}次: {type(exc).__name__}: {exc}")
                self.failover()
        raise TdxSourceError(f"{method}连续{self.retries}次失败: " + "; ".join(errors))

    def resolve_instrument(self, symbol: str, market_hint: str = "auto") -> Instrument:
        """从证券列表解析代码、名称、市场和价格精度。"""

        code = normalize_symbol(symbol)
        market, exchange, exchange_name = resolve_market(code, market_hint)
        count = int(self._query("get_security_count", market))
        page_size = 1000
        for start in range(0, count, page_size):
            page = self._query("get_security_list", market, start, none_is_empty=True)
            for row in page:
                if row.get("code") != code:
                    continue
                decimal_point = int(row.get("decimal_point", 0))
                volume_unit = int(row.get("volunit", 0))
                if decimal_point < 1 or decimal_point > 4:
                    raise InstrumentError(f"证券{code}返回不支持的价格小数位: {decimal_point}")
                if volume_unit != 100:
                    raise InstrumentError(f"证券{code}每手{volume_unit}份，不属于本工具支持的A股/ETF口径")
                return Instrument(
                    code=code,
                    market=market,
                    exchange=exchange,
                    exchange_name=exchange_name,
                    name=str(row.get("name", "")).strip(),
                    decimal_point=decimal_point,
                    volume_unit=volume_unit,
                )
        raise InstrumentError(f"未在{exchange_name}证券列表中找到代码{code}")

    def trading_days(self, instrument: Instrument, start: date, end: date) -> list[dict[str, Any]]:
        """分页获取区间内日 K，作为交易日和日级校验锚点。"""

        daily_rows: list[dict[str, Any]] = []
        offset = 0
        page_size = 800
        while True:
            page = self._query(
                "get_security_bars",
                9,
                instrument.market,
                instrument.code,
                offset,
                page_size,
            )
            if not page:
                break
            daily_rows.extend(page)
            oldest = min(date(row["year"], row["month"], row["day"]) for row in page)
            if oldest <= start or len(page) < page_size:
                break
            offset += page_size
        selected = []
        for row in daily_rows:
            trade_date = date(row["year"], row["month"], row["day"])
            if start <= trade_date <= end:
                normalized = dict(row)
                normalized["trade_date"] = trade_date.isoformat()
                selected.append(normalized)
        return sorted(selected, key=lambda row: row["trade_date"])

    def minute_anchors(self, instrument: Instrument, trade_date: date) -> list[dict[str, Any]]:
        """获取单日 240 条分钟收盘与成交量锚点。"""

        return self._query(
            "get_history_minute_time_data",
            instrument.market,
            instrument.code,
            int(trade_date.strftime("%Y%m%d")),
        )
