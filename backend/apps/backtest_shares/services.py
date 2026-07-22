from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from rest_framework import serializers

from .models import BacktestShare


def _json_safe_value(value: Any) -> Any:
    """把已校验的 DRF 值转成 JSONField 可稳定保存的基本类型。"""

    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe_value(item) for item in value]
    return value


def public_parameters(serializer: serializers.Serializer) -> dict:
    """只保存可见请求字段，排除 HiddenField 注入的其他策略默认值。"""

    return {
        name: _json_safe_value(serializer.validated_data[name])
        for name, field in serializer.fields.items()
        if not field.write_only and name in serializer.validated_data
    }


def create_backtest_share(
    *,
    creator,
    parameters: dict,
    result: dict,
    strategy_type: str,
) -> BacktestShare:
    """一次写入参数和结果，之后仅通过公开详情接口只读访问。"""

    return BacktestShare.objects.create(
        creator=creator,
        strategy_type=strategy_type,
        parameter_snapshot=parameters,
        result_snapshot=_json_safe_value(result),
    )
