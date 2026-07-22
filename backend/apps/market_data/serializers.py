from __future__ import annotations

from rest_framework import serializers

from .aggregation import INTERVALS
from .instrument import InstrumentError, normalize_symbol
from .models import MarketDataExtraction


class SymbolSerializer(serializers.Serializer):
    symbol = serializers.CharField(max_length=6)

    def validate_symbol(self, value: str) -> str:
        try:
            return normalize_symbol(value)
        except InstrumentError as exc:
            raise serializers.ValidationError(str(exc)) from exc


class KlineQuerySerializer(serializers.Serializer):
    start = serializers.DateField()
    end = serializers.DateField()
    interval = serializers.ChoiceField(choices=("auto", *INTERVALS), default="auto", required=False)

    def validate(self, attrs):
        if attrs["start"] > attrs["end"]:
            raise serializers.ValidationError({"end": "结束日期不能早于开始日期"})
        return attrs


class MarketDataExtractionSerializer(serializers.ModelSerializer):
    progress_percent = serializers.IntegerField(read_only=True)

    class Meta:
        model = MarketDataExtraction
        fields = (
            "id",
            "symbol",
            "exchange",
            "instrument_name",
            "status",
            "requested_start",
            "requested_end",
            "actual_start",
            "actual_end",
            "total_days",
            "completed_days",
            "progress_percent",
            "message",
            "error",
            "created_at",
            "updated_at",
            "started_at",
            "finished_at",
        )
        read_only_fields = fields
