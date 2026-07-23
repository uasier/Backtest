from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from apps.market_data.serializers import SymbolSerializer


class DrawdownAnalysisRequestSerializer(SymbolSerializer):
    symbol = serializers.CharField(max_length=6, help_text="六位沪深证券代码")
    start = serializers.DateField(help_text="分析开始日期")
    end = serializers.DateField(help_text="分析结束日期")
    drawdown_threshold = serializers.DecimalField(
        max_digits=8,
        decimal_places=6,
        min_value=Decimal("0.000001"),
        max_value=Decimal("0.999999"),
        help_text="收盘价相对历史最高收盘价的回撤买点阈值",
    )
    target_return = serializers.DecimalField(
        max_digits=8,
        decimal_places=6,
        min_value=Decimal("0.000001"),
        max_value=Decimal("2"),
        help_text="候选买点需要达到的目标收盘收益率",
    )

    def validate(self, attrs):
        if attrs["start"] > attrs["end"]:
            raise serializers.ValidationError({"end": "结束日期不能早于开始日期"})
        return attrs
