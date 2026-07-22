from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.permissions.drf import HasPermissionCode

from .serializers import TradingFeeConfigWriteSerializer
from .services import save_user_trading_fees, trading_fee_config_payload


class MyTradingFeeConfigView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_map = {
        "GET": "account:trading-fee:view",
        "PUT": "account:trading-fee:update",
    }

    def get(self, request: Request) -> Response:
        return Response(trading_fee_config_payload(request.user))

    def put(self, request: Request) -> Response:
        serializer = TradingFeeConfigWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(save_user_trading_fees(request.user, serializer.validated_data))
