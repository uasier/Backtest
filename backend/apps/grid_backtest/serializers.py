from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from apps.market_data.aggregation import INTERVALS
from apps.market_data.serializers import SymbolSerializer


class GridBacktestRequestSerializer(SymbolSerializer):
    start = serializers.DateField()
    end = serializers.DateField()
    interval = serializers.ChoiceField(choices=("auto", *INTERVALS), default="auto", required=False)
    lower_price = serializers.DecimalField(
        max_digits=18,
        decimal_places=4,
        min_value=Decimal("0.0001"),
    )
    upper_price = serializers.DecimalField(
        max_digits=18,
        decimal_places=4,
        min_value=Decimal("0.0001"),
    )
    grid_count = serializers.IntegerField(min_value=2, max_value=50)
    quantity_per_grid = serializers.IntegerField(min_value=100, max_value=100_000_000)
    initial_cash = serializers.DecimalField(
        max_digits=24,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    def validate_quantity_per_grid(self, value: int) -> int:
        if value % 100:
            raise serializers.ValidationError("每格交易数量必须是 100 的整数倍")
        return value

    def validate(self, attrs):
        if attrs["start"] > attrs["end"]:
            raise serializers.ValidationError({"end": "结束日期不能早于开始日期"})
        if attrs["upper_price"] <= attrs["lower_price"]:
            raise serializers.ValidationError({"upper_price": "网格上界必须大于下界"})
        return attrs
