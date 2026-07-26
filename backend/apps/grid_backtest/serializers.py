from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from apps.market_data.aggregation import INTERVALS
from apps.market_data.serializers import SymbolSerializer


class GridBacktestRequestSerializer(SymbolSerializer):
    """动态双向委托网格回测请求。

    模式相关字段按需必填：price 模式要求 price_step，percent 模式要求
    percent_step；quantity 模式要求 quantity_per_trade，amount 模式要求
    amount_per_trade。未使用的字段不注入默认值，保证分享参数快照只保存
    与本次请求真正相关的参数。
    """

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

    # 委托间距：price 按固定价差（元），percent 按固定涨跌幅（百分数，2 表示 2%）。
    grid_mode = serializers.ChoiceField(choices=("price", "percent"), default="price", required=False)
    price_step = serializers.DecimalField(
        max_digits=18,
        decimal_places=4,
        min_value=Decimal("0.0001"),
        required=False,
    )
    percent_step = serializers.DecimalField(
        max_digits=18,
        decimal_places=4,
        min_value=Decimal("0.0001"),
        max_value=Decimal("100.0000"),
        required=False,
    )

    # 单笔规模：quantity 按固定股数，amount 按固定金额。
    trade_mode = serializers.ChoiceField(choices=("quantity", "amount"), default="quantity", required=False)
    quantity_per_trade = serializers.IntegerField(min_value=100, max_value=100_000_000, required=False)
    amount_per_trade = serializers.DecimalField(
        max_digits=24,
        decimal_places=2,
        min_value=Decimal("1.00"),
        required=False,
    )

    # 资金与持仓
    initial_position = serializers.IntegerField(min_value=0, max_value=100_000_000, default=0, required=False)
    initial_cash = serializers.DecimalField(
        max_digits=24,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    def validate_quantity_per_trade(self, value: int) -> int:
        if value % 100:
            raise serializers.ValidationError("每次交易股数必须是 100 的整数倍")
        return value

    def validate_initial_position(self, value: int) -> int:
        if value % 100:
            raise serializers.ValidationError("初始持仓必须是 100 的整数倍")
        return value

    def validate(self, attrs):
        if attrs["start"] > attrs["end"]:
            raise serializers.ValidationError({"end": "结束日期不能早于开始日期"})
        if attrs["upper_price"] <= attrs["lower_price"]:
            raise serializers.ValidationError({"upper_price": "网格上界必须大于下界"})

        if attrs["grid_mode"] == "price":
            if attrs.get("price_step") is None:
                raise serializers.ValidationError({"price_step": "价格模式下必须指定触发价差"})
            attrs.pop("percent_step", None)
        else:
            if attrs.get("percent_step") is None:
                raise serializers.ValidationError({"percent_step": "涨幅模式下必须指定触发涨跌幅"})
            attrs.pop("price_step", None)

        if attrs["trade_mode"] == "quantity":
            if attrs.get("quantity_per_trade") is None:
                raise serializers.ValidationError({"quantity_per_trade": "按股数交易时必须指定每次交易股数"})
            attrs.pop("amount_per_trade", None)
        else:
            if attrs.get("amount_per_trade") is None:
                raise serializers.ValidationError({"amount_per_trade": "按金额交易时必须指定每次交易金额"})
            attrs.pop("quantity_per_trade", None)

        return attrs
