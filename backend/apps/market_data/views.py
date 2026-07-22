from __future__ import annotations

from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.permissions.drf import HasPermissionCode

from . import services
from .aggregation import suggested_interval
from .instrument import InstrumentError, normalize_symbol
from .serializers import KlineQuerySerializer, MarketDataExtractionSerializer, SymbolSerializer
from .storage import TooManyBarsError


def _validated_path_symbol(symbol: str) -> str:
    try:
        return normalize_symbol(symbol)
    except InstrumentError as exc:
        raise serializers.ValidationError({"symbol": str(exc)}) from exc


class MarketDataExtractionCreateView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "market:kline:extract"

    def post(self, request: Request) -> Response:
        serializer = SymbolSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job, created = services.create_extraction(
            serializer.validated_data["symbol"],
            user=request.user,
        )
        return Response(
            MarketDataExtractionSerializer(job).data,
            status=status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK,
        )


class MarketDataExtractionStatusView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "market:kline:view"

    def get(self, request: Request, symbol: str) -> Response:
        job = services.latest_extraction(_validated_path_symbol(symbol))
        if job is None:
            return Response({"detail": "尚未提取该证券数据"}, status=status.HTTP_404_NOT_FOUND)
        payload = MarketDataExtractionSerializer(job).data
        try:
            _, metadata = services.dataset_coverage(symbol)
            payload["available_coverage"] = metadata.get("coverage")
        except services.MarketDataNotReadyError:
            payload["available_coverage"] = None
        return Response(payload)


class KlineCoverageView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "market:kline:view"

    def get(self, request: Request, symbol: str) -> Response:
        try:
            job, metadata = services.dataset_coverage(_validated_path_symbol(symbol))
        except services.MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "symbol": job.symbol,
                "exchange": job.exchange,
                "name": job.instrument_name,
                **metadata,
            }
        )


class KlineRangeView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "market:kline:view"

    def get(self, request: Request, symbol: str) -> Response:
        symbol = _validated_path_symbol(symbol)
        serializer = KlineQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        try:
            return Response(
                services.query_kline(
                    symbol,
                    start=params["start"],
                    end=params["end"],
                    interval=params["interval"],
                )
            )
        except TooManyBarsError as exc:
            requested = params["interval"]
            if requested == "auto":
                requested = suggested_interval("1m", params["start"], params["end"])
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
        except services.MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
