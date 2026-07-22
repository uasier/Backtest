from rest_framework import serializers

from .models import BacktestShare


class BacktestShareCreatedSerializer(serializers.ModelSerializer):
    """分享创建后只返回组装公开链接所需的信息。"""

    strategy = serializers.CharField(source="strategy_type")

    class Meta:
        model = BacktestShare
        fields = ("token", "strategy", "schema_version", "created_at")


class PublicBacktestShareSerializer(BacktestShareCreatedSerializer):
    """公开输出不包含创建人，避免将账号信息带入分享页。"""

    parameters = serializers.JSONField(source="parameter_snapshot")
    result = serializers.JSONField(source="result_snapshot")

    class Meta(BacktestShareCreatedSerializer.Meta):
        fields = (
            "token",
            "strategy",
            "parameters",
            "result",
            "schema_version",
            "created_at",
        )
