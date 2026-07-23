from __future__ import annotations

from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.market_data.instrument import InstrumentError, normalize_symbol
from apps.market_data.services import MarketDataNotReadyError
from apps.market_data.storage import TooManyBarsError
from apps.market_data.views import (
    MarketDataExtractionCreateView,
    MarketDataExtractionStatusView,
)
from apps.permissions.drf import HasPermissionCode

from .engine import DrawdownAnalysisError
from .serializers import DrawdownAnalysisRequestSerializer
from .services import drawdown_analysis_coverage, execute_drawdown_analysis


def _validated_path_symbol(symbol: str) -> str:
    try:
        return normalize_symbol(symbol)
    except InstrumentError as exc:
        raise serializers.ValidationError({"symbol": str(exc)}) from exc


class DrawdownAnalysisMarketDataPrepareView(MarketDataExtractionCreateView):
    permission_code = "backtest:drawdown-analysis:view"


class DrawdownAnalysisMarketDataStatusView(MarketDataExtractionStatusView):
    permission_code = "backtest:drawdown-analysis:view"


class DrawdownAnalysisCoverageView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "backtest:drawdown-analysis:view"

    def get(self, request: Request, symbol: str) -> Response:
        try:
            return Response(drawdown_analysis_coverage(_validated_path_symbol(symbol)))
        except MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)


class DrawdownAnalysisRunView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "backtest:drawdown-analysis:run"

    def post(self, request: Request) -> Response:
        serializer = DrawdownAnalysisRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            return Response(execute_drawdown_analysis(serializer.validated_data))
        except TooManyBarsError as exc:
            return Response(
                {"detail": str(exc), "count": exc.count, "max_bars": exc.maximum},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except DrawdownAnalysisError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
