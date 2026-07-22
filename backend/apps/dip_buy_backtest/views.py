from __future__ import annotations

from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backtest_shares.models import BacktestShare
from apps.backtest_shares.views import BacktestShareCreateView
from apps.market_data.instrument import InstrumentError, normalize_symbol
from apps.market_data.services import MarketDataNotReadyError
from apps.market_data.storage import TooManyBarsError
from apps.market_data.views import (
    MarketDataExtractionCreateView,
    MarketDataExtractionStatusView,
)
from apps.permissions.drf import HasPermissionCode

from .engine import DipBuyBacktestError
from .serializers import (
    DipBuyBacktestRequestSerializer,
    DrawdownBuyBacktestRequestSerializer,
    PositionLossBacktestRequestSerializer,
)
from .services import (
    dip_buy_backtest_coverage,
    drawdown_buy_backtest_coverage,
    execute_dip_buy_backtest,
    execute_drawdown_buy_backtest,
    execute_position_loss_backtest,
    position_loss_backtest_coverage,
)


def _validated_path_symbol(symbol: str) -> str:
    try:
        return normalize_symbol(symbol)
    except InstrumentError as exc:
        raise serializers.ValidationError({"symbol": str(exc)}) from exc


class DipBuyBacktestMarketDataPrepareView(MarketDataExtractionCreateView):
    permission_code = "backtest:dip-buy:view"


class DipBuyBacktestMarketDataStatusView(MarketDataExtractionStatusView):
    permission_code = "backtest:dip-buy:view"


class PositionLossBacktestMarketDataPrepareView(MarketDataExtractionCreateView):
    permission_code = "backtest:position-loss:view"


class PositionLossBacktestMarketDataStatusView(MarketDataExtractionStatusView):
    permission_code = "backtest:position-loss:view"


class DrawdownBuyBacktestMarketDataPrepareView(MarketDataExtractionCreateView):
    permission_code = "backtest:drawdown-buy:view"


class DrawdownBuyBacktestMarketDataStatusView(MarketDataExtractionStatusView):
    permission_code = "backtest:drawdown-buy:view"


class DownAddBacktestCoverageView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    coverage_service = None

    def get(self, request: Request, symbol: str) -> Response:
        try:
            return Response(self.coverage_service(_validated_path_symbol(symbol), user=request.user))
        except MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)


class DownAddBacktestRunView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    serializer_class = None
    execute_service = None

    def post(self, request: Request) -> Response:
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            return Response(self.execute_service(serializer.validated_data, user=request.user))
        except TooManyBarsError as exc:
            return Response(
                {
                    "detail": str(exc),
                    "count": exc.count,
                    "max_bars": exc.maximum,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except DipBuyBacktestError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class DipBuyBacktestCoverageView(DownAddBacktestCoverageView):
    permission_code = "backtest:dip-buy:view"
    coverage_service = staticmethod(dip_buy_backtest_coverage)


class DipBuyBacktestRunView(DownAddBacktestRunView):
    permission_code = "backtest:dip-buy:run"
    serializer_class = DipBuyBacktestRequestSerializer
    execute_service = staticmethod(execute_dip_buy_backtest)


class PositionLossBacktestCoverageView(DownAddBacktestCoverageView):
    permission_code = "backtest:position-loss:view"
    coverage_service = staticmethod(position_loss_backtest_coverage)


class PositionLossBacktestRunView(DownAddBacktestRunView):
    permission_code = "backtest:position-loss:run"
    serializer_class = PositionLossBacktestRequestSerializer
    execute_service = staticmethod(execute_position_loss_backtest)


class DrawdownBuyBacktestCoverageView(DownAddBacktestCoverageView):
    permission_code = "backtest:drawdown-buy:view"
    coverage_service = staticmethod(drawdown_buy_backtest_coverage)


class DrawdownBuyBacktestRunView(DownAddBacktestRunView):
    permission_code = "backtest:drawdown-buy:run"
    serializer_class = DrawdownBuyBacktestRequestSerializer
    execute_service = staticmethod(execute_drawdown_buy_backtest)


class DipBuyBacktestShareCreateView(BacktestShareCreateView):
    """跌幅加仓页专属分享入口。"""

    permission_code = "backtest:dip-buy:run"
    serializer_class = DipBuyBacktestRequestSerializer
    execute_service = staticmethod(execute_dip_buy_backtest)
    strategy_type = BacktestShare.StrategyType.DAILY_DROP


class PositionLossBacktestShareCreateView(BacktestShareCreateView):
    """持仓亏损加仓页专属分享入口。"""

    permission_code = "backtest:position-loss:run"
    serializer_class = PositionLossBacktestRequestSerializer
    execute_service = staticmethod(execute_position_loss_backtest)
    strategy_type = BacktestShare.StrategyType.POSITION_LOSS


class DrawdownBuyBacktestShareCreateView(BacktestShareCreateView):
    """回撤档位买入页专属分享入口。"""

    permission_code = "backtest:drawdown-buy:run"
    serializer_class = DrawdownBuyBacktestRequestSerializer
    execute_service = staticmethod(execute_drawdown_buy_backtest)
    strategy_type = BacktestShare.StrategyType.DRAWDOWN
