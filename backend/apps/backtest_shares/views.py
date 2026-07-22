from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dip_buy_backtest.engine import DipBuyBacktestError
from apps.grid_backtest.engine import GridBacktestError
from apps.market_data.services import MarketDataNotReadyError
from apps.market_data.storage import TooManyBarsError
from apps.permissions.drf import HasPermissionCode

from .models import BacktestShare
from .serializers import BacktestShareCreatedSerializer, PublicBacktestShareSerializer
from .services import create_backtest_share, public_parameters


class BacktestShareCreateView(APIView):
    """用策略页的原始请求重新执行回测，并冻结权威结果。"""

    permission_classes = [IsAuthenticated, HasPermissionCode]
    serializer_class = None
    execute_service = None
    strategy_type = None

    def post(self, request: Request) -> Response:
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = self.execute_service(serializer.validated_data, user=request.user)
        except TooManyBarsError as exc:
            return Response(
                {"detail": str(exc), "count": exc.count, "max_bars": exc.maximum},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except MarketDataNotReadyError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except (DipBuyBacktestError, GridBacktestError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        share = create_backtest_share(
            creator=request.user,
            parameters=public_parameters(serializer),
            result=result,
            strategy_type=self.strategy_type,
        )
        return Response(
            BacktestShareCreatedSerializer(share).data,
            status=status.HTTP_201_CREATED,
        )


class PublicBacktestShareDetailView(APIView):
    """持有链接的访客无需登录即可读取完整只读快照。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request: Request, token) -> Response:
        share = get_object_or_404(BacktestShare, token=token)
        return Response(PublicBacktestShareSerializer(share).data)
