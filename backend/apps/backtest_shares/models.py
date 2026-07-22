import uuid

from django.conf import settings
from django.db import models


class BacktestShare(models.Model):
    """冻结分享时的策略参数与权威回测结果。"""

    class StrategyType(models.TextChoices):
        GRID = "grid", "固定价格网格"
        DAILY_DROP = "daily_drop", "跌幅加仓"
        DRAWDOWN = "drawdown", "回撤档位买入"
        POSITION_LOSS = "position_loss", "持仓亏损加仓"

    token = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        primary_key=True,
        verbose_name="公开分享令牌",
    )
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="backtest_shares",
        verbose_name="创建人",
    )
    strategy_type = models.CharField(
        choices=StrategyType.choices,
        db_index=True,
        max_length=32,
        verbose_name="策略类型",
    )
    parameter_snapshot = models.JSONField(verbose_name="策略参数快照")
    result_snapshot = models.JSONField(verbose_name="回测结果快照")
    schema_version = models.PositiveSmallIntegerField(
        default=2,
        verbose_name="快照协议版本",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name="创建时间",
    )

    class Meta:
        db_table = "backtest_shares"
        ordering = ["-created_at"]
        verbose_name = "公开回测快照"
        verbose_name_plural = "公开回测快照"

    def __str__(self) -> str:
        return f"{self.get_strategy_type_display()} {self.token}"
