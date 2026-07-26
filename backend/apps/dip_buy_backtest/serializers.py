from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from apps.market_data.serializers import SymbolSerializer

from .engine import DAILY_DROP_STRATEGY, DRAWDOWN_BUY_STRATEGY, POSITION_LOSS_STRATEGY


class DownAddBacktestRequestSerializer(SymbolSerializer):
    symbol = serializers.CharField(max_length=6, help_text="六位沪深证券代码")
    start = serializers.DateField(help_text="回测开始日期")
    end = serializers.DateField(help_text="回测结束日期")
    take_profit_threshold = serializers.DecimalField(
        max_digits=8,
        decimal_places=6,
        min_value=Decimal("0.000001"),
        max_value=Decimal("2"),
        help_text="整体持仓预计净收益清仓比例",
    )
    quantity_per_add = serializers.IntegerField(
        required=False,
        min_value=100,
        max_value=100_000_000,
        help_text="每个触发档位买入的股数或份数，必须是 100 的整数倍",
    )
    amount_per_add = serializers.DecimalField(
        required=False,
        max_digits=24,
        decimal_places=2,
        min_value=Decimal("0.01"),
        help_text="每个触发档位的证券成交金额，按实际买入价向下换算为整手",
    )
    initial_cash = serializers.DecimalField(
        max_digits=24,
        decimal_places=2,
        min_value=Decimal("0.01"),
        help_text="回测初始现金，单位为元",
    )

    def validate_quantity_per_add(self, value: int) -> int:
        if value % 100:
            raise serializers.ValidationError("每次加仓数量必须是 100 的整数倍")
        return value

    def validate(self, attrs):
        if attrs["start"] > attrs["end"]:
            raise serializers.ValidationError({"end": "结束日期不能早于开始日期"})
        quantity = attrs.get("quantity_per_add")
        amount = attrs.get("amount_per_add")
        if (quantity is None) == (amount is None):
            raise serializers.ValidationError(
                {
                    "amount_per_add": "每次加仓数量与每次加仓金额必须且只能设置一个",
                    "quantity_per_add": "每次加仓数量与每次加仓金额必须且只能设置一个",
                }
            )
        return attrs


class DipBuyBacktestRequestSerializer(DownAddBacktestRequestSerializer):
    strategy_type = serializers.HiddenField(
        default=DAILY_DROP_STRATEGY,
        help_text="跌幅加仓策略固定标识",
    )
    drop_threshold = serializers.DecimalField(
        max_digits=8,
        decimal_places=6,
        min_value=Decimal("0.000001"),
        max_value=Decimal("0.5"),
        help_text="单日收盘跌幅触发比例",
    )
    drawdown_threshold = serializers.HiddenField(
        default=Decimal("0.02"),
        help_text="回撤买入策略默认档位，仅用于统一引擎契约",
    )
    position_loss_threshold = serializers.HiddenField(
        default=Decimal("0.02"),
        help_text="持仓亏损策略默认档位，仅用于统一引擎契约",
    )


class PositionLossBacktestRequestSerializer(DownAddBacktestRequestSerializer):
    strategy_type = serializers.HiddenField(
        default=POSITION_LOSS_STRATEGY,
        help_text="持仓亏损加仓策略固定标识",
    )
    drop_threshold = serializers.HiddenField(
        default=Decimal("0.03"),
        help_text="跌幅加仓策略默认阈值，仅用于统一引擎契约",
    )
    drawdown_threshold = serializers.HiddenField(
        default=Decimal("0.02"),
        help_text="回撤买入策略默认档位，仅用于统一引擎契约",
    )
    position_loss_threshold = serializers.DecimalField(
        max_digits=8,
        decimal_places=6,
        min_value=Decimal("0.000001"),
        max_value=Decimal("0.5"),
        help_text="整体持仓预计净亏损的累计加仓档位比例",
    )


class DrawdownBuyBacktestRequestSerializer(DownAddBacktestRequestSerializer):
    """回撤档位买入页专属参数契约。"""

    strategy_type = serializers.HiddenField(
        default=DRAWDOWN_BUY_STRATEGY,
        help_text="回撤买入策略固定标识",
    )
    drop_threshold = serializers.HiddenField(
        default=Decimal("0.03"),
        help_text="跌幅加仓策略默认阈值，仅用于统一引擎契约",
    )
    position_loss_threshold = serializers.HiddenField(
        default=Decimal("0.02"),
        help_text="持仓亏损策略默认档位，仅用于统一引擎契约",
    )
    drawdown_threshold = serializers.DecimalField(
        max_digits=8,
        decimal_places=6,
        min_value=Decimal("0.000001"),
        max_value=Decimal("0.5"),
        help_text="相对本轮最高收盘价的累计回撤买入档位比例",
    )
