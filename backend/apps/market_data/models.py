from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q


class MarketDataExtraction(models.Model):
    """记录五年行情提取进度，并指向最后完整生成的数据快照。"""

    class Status(models.TextChoices):
        QUEUED = "queued", "排队中"
        RUNNING = "running", "提取中"
        SUCCEEDED = "succeeded", "已完成"
        FAILED = "failed", "失败"

    symbol = models.CharField(db_index=True, max_length=6, verbose_name="证券代码")
    exchange = models.CharField(blank=True, max_length=2, verbose_name="交易所")
    instrument_name = models.CharField(blank=True, max_length=80, verbose_name="证券名称")
    status = models.CharField(
        choices=Status.choices,
        db_index=True,
        default=Status.QUEUED,
        max_length=16,
        verbose_name="任务状态",
    )
    requested_start = models.DateField(verbose_name="请求开始日期")
    requested_end = models.DateField(verbose_name="请求结束日期")
    actual_start = models.DateField(blank=True, null=True, verbose_name="实际开始日期")
    actual_end = models.DateField(blank=True, null=True, verbose_name="实际结束日期")
    total_days = models.PositiveIntegerField(default=0, verbose_name="交易日总数")
    completed_days = models.PositiveIntegerField(default=0, verbose_name="已完成交易日数")
    message = models.CharField(blank=True, max_length=255, verbose_name="进度说明")
    error = models.TextField(blank=True, verbose_name="失败原因")
    dataset_path = models.CharField(blank=True, max_length=255, verbose_name="数据快照相对路径")
    metadata = models.JSONField(blank=True, default=dict, verbose_name="数据集元数据")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="market_data_extractions",
        verbose_name="创建人",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")
    started_at = models.DateTimeField(blank=True, null=True, verbose_name="开始时间")
    finished_at = models.DateTimeField(blank=True, null=True, verbose_name="结束时间")

    class Meta:
        db_table = "market_data_extraction"
        indexes = [
            models.Index(fields=["symbol", "-created_at"], name="market_symbol_created_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                condition=Q(status__in=("queued", "running")),
                fields=["symbol"],
                name="market_one_active_symbol",
            ),
        ]
        verbose_name = "行情提取任务"
        verbose_name_plural = verbose_name

    @property
    def progress_percent(self) -> int:
        if self.status == self.Status.SUCCEEDED:
            return 100
        if not self.total_days:
            return 0
        return min(99, round(self.completed_days * 100 / self.total_days))

    def __str__(self) -> str:
        return f"{self.symbol}:{self.status}"
