from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .defaults import DEFAULT_TRADING_FEES


class TradingFeeConfig(models.Model):
    """每个本地用户独立维护一份回测交易费用。"""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="trading_fee_config",
        verbose_name="用户",
    )
    commission_rate = models.DecimalField(
        decimal_places=6,
        default=DEFAULT_TRADING_FEES["commission_rate"],
        max_digits=8,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("0.02"))],
        verbose_name="佣金率",
    )
    min_commission = models.DecimalField(
        decimal_places=2,
        default=DEFAULT_TRADING_FEES["min_commission"],
        max_digits=12,
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name="最低佣金",
    )
    stamp_duty_rate = models.DecimalField(
        decimal_places=6,
        default=DEFAULT_TRADING_FEES["stamp_duty_rate"],
        max_digits=8,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("0.02"))],
        verbose_name="卖出印花税率",
    )
    slippage_rate = models.DecimalField(
        decimal_places=6,
        default=DEFAULT_TRADING_FEES["slippage_rate"],
        max_digits=8,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("0.1"))],
        verbose_name="单边滑点率",
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "trading_fee_config"
        verbose_name = "用户交易费用配置"
        verbose_name_plural = "用户交易费用配置"

    def __str__(self) -> str:
        return f"{self.user.username} 的交易费用"
