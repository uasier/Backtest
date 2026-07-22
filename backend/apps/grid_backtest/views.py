from __future__ import annotations

from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.backtest_shares.models import BacktestShare
from apps.backtest_shares.views import BacktestShareCreateView
from apps.market_data.aggregation import suggested_interval
from apps.market_data.instrument import InstrumentError, normalize_symbol
from apps.market_data.services import MarketDataNotReadyError
from apps.market_data.storage import TooManyBarsError
from apps.market_data.views import (
    MarketDataExtractionCreateView,
    MarketDataExtractionStatusView,
)
from apps.permissions.drf import HasPermissionCode

from .engine import GridBacktestError
from .serializers import GridBacktestRequestSerializer
from .services import execute_grid_backtest, grid_backtest_coverage


def _validated_path_symbol(symbol: str) -> str:
    try:
        return normalize_symbol(symbol)
    except InstrumentError as exc:
        raise serializers.ValidationError({"symbol": str(exc)}) from exc


class GridBacktestMarketDataPrepareView(MarketDataExtractionCreateView):
    permission_code = "backtest:grid:view"


class GridBacktestMarketDataStatusView(MarketDataExtractionStatusView):
    permission_code = "backtest:grid:view"


class GridBacktestCoverageView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "backtest:grid:view"

    def get(self, request: Request, symbol: str) -> Response:
        try:
            return Response(grid_backtest_coverage(_validated_path_symbol(symbol), user=request.user))
        except MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)


class GridBacktestRunView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "backtest:grid:run"

    def post(self, request: Request) -> Response:
        serializer = GridBacktestRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        try:
            return Response(execute_grid_backtest(params, user=request.user))
        except TooManyBarsError as exc:
            requested = params["interval"]
            if requested == "auto":
                requested = "1m"
            return Response(
                {
                    "detail": str(exc),
                    "count": exc.count,
                    "max_bars": exc.maximum,
                    "suggested_interval": suggested_interval(
                        requested,
                        params["start"],
                        params["end"],
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except GridBacktestError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class GridBacktestShareCreateView(BacktestShareCreateView):
    """网格页专属分享入口，沿用网格运行权限与参数契约。"""

    permission_code = "backtest:grid:run"
    serializer_class = GridBacktestRequestSerializer
    execute_service = staticmethod(execute_grid_backtest)
    strategy_type = BacktestShare.StrategyType.GRID
