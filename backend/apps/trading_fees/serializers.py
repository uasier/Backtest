from decimal import Decimal

from rest_framework import serializers


class TradingFeeConfigWriteSerializer(serializers.Serializer):
    commission_rate = serializers.DecimalField(
        decimal_places=6,
        max_digits=8,
        max_value=Decimal("0.02"),
        min_value=Decimal("0"),
    )
    min_commission = serializers.DecimalField(
        decimal_places=2,
        max_digits=12,
        min_value=Decimal("0"),
    )
    stamp_duty_rate = serializers.DecimalField(
        decimal_places=6,
        max_digits=8,
        max_value=Decimal("0.02"),
        min_value=Decimal("0"),
    )
    slippage_rate = serializers.DecimalField(
        decimal_places=6,
        max_digits=8,
        max_value=Decimal("0.1"),
        min_value=Decimal("0"),
    )
