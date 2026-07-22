from __future__ import annotations

from decimal import Decimal
from typing import Any

from .defaults import DEFAULT_TRADING_FEES, TRADING_FEE_FIELDS
from .models import TradingFeeConfig


def _is_authenticated(user: Any) -> bool:
    return bool(user and getattr(user, "is_authenticated", False))


def _config_for_user(user: Any) -> TradingFeeConfig | None:
    if not _is_authenticated(user):
        return None
    return TradingFeeConfig.objects.filter(user=user).first()


def _decimal_fee_values(config: TradingFeeConfig | None) -> dict[str, Decimal]:
    values = config or DEFAULT_TRADING_FEES
    return {field: getattr(values, field) if config else values[field] for field in TRADING_FEE_FIELDS}


def _fee_values(config: TradingFeeConfig | None) -> dict[str, float]:
    return {field: float(value) for field, value in _decimal_fee_values(config).items()}


def user_trading_fee_values(user: Any) -> tuple[dict[str, float], bool]:
    """读取用户费用；未配置时只返回系统默认，不在读请求中创建记录。"""

    config = _config_for_user(user)
    return _fee_values(config), config is not None


def user_trading_fee_decimals(user: Any) -> tuple[dict[str, Decimal], bool]:
    """为回测计算读取 Decimal 费用，避免财务计算混入浮点数。"""

    config = _config_for_user(user)
    return _decimal_fee_values(config), config is not None


def trading_fee_config_payload(user: Any) -> dict:
    config = _config_for_user(user)
    return {
        **_fee_values(config),
        "is_customized": config is not None,
        "updated_at": config.updated_at if config else None,
    }


def save_user_trading_fees(user: Any, values: dict) -> dict:
    TradingFeeConfig.objects.update_or_create(user=user, defaults=values)
    return trading_fee_config_payload(user)
