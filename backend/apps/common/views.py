from datetime import timedelta
from typing import Optional

from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.permissions.drf import HasPermissionCode

from .filters import text_filter_value
from .models import ApiAbnormalResponseLog
from .serializers import ApiAbnormalResponseHandleSerializer, ApiAbnormalResponseLogSerializer


class ApiAbnormalResponsePagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


def _status_class_range(value: str) -> Optional[tuple[int, int]]:
    text = str(value or "").strip().lower()
    if not text:
        return None
    # 接受 4xx / 4x / 4 / 404 等常见输入，统一映射到对应百位区间。
    if text.endswith("xx") and len(text) >= 3:
        text = text[:-2]
    elif text.endswith("x") and len(text) >= 2:
        text = text[:-1]
    if text.isdigit():
        if len(text) >= 3:
            prefix = int(text[0])
        else:
            prefix = int(text)
        if 1 <= prefix <= 5:
            return prefix * 100, (prefix + 1) * 100
    return None


def _filtered_abnormal_queryset(params):
    qs = ApiAbnormalResponseLog.objects.all()
    days = params.get("days")
    if days:
        if isinstance(days, bool):
            days_value = 0
        else:
            try:
                days_value = int(days)
            except (TypeError, ValueError):
                days_value = 0
        if days_value > 0:
            qs = qs.filter(requested_at__gte=timezone.now() - timedelta(days=days_value))

    handled_status = text_filter_value(params, "handled_status")
    if handled_status:
        qs = qs.filter(handled_status=handled_status)
    method = text_filter_value(params, "method")
    if method:
        qs = qs.filter(method=str(method).upper())
    status_code = params.get("status_code")
    if status_code not in (None, ""):
        if isinstance(status_code, bool):
            return qs.none()
        try:
            qs = qs.filter(status_code=int(status_code))
        except (TypeError, ValueError):
            qs = qs.none()
    status_class = text_filter_value(params, "status_class")
    if status_class:
        status_range = _status_class_range(str(status_class))
        if status_range is not None:
            lower, upper = status_range
            qs = qs.filter(status_code__gte=lower, status_code__lt=upper)
    reason_type = text_filter_value(params, "reason_type")
    if reason_type:
        qs = qs.filter(reason_types__icontains=reason_type)
    requester_id = params.get("requester_id")
    if requester_id not in (None, ""):
        if isinstance(requester_id, bool):
            return qs.none()
        try:
            qs = qs.filter(requester_id=int(requester_id))
        except (TypeError, ValueError):
            qs = qs.none()
    requester = text_filter_value(params, "requester")
    if requester:
        qs = qs.filter(
            Q(requester_username__icontains=requester)
            | Q(requester_display__icontains=requester)
        )
    request_id = text_filter_value(params, "request_id")
    if request_id:
        qs = qs.filter(Q(request_id=request_id) | Q(trace_id=request_id))
    path = text_filter_value(params, "path")
    if path:
        qs = qs.filter(path__icontains=path)
    q = text_filter_value(params, "q")
    if q:
        qs = qs.filter(
            Q(path__icontains=q)
            | Q(full_path__icontains=q)
            | Q(request_id__icontains=q)
            | Q(trace_id__icontains=q)
            | Q(error_message__icontains=q)
            | Q(response_body__icontains=q)
            | Q(request_body__icontains=q)
        )
    return qs


def _count_rows(qs, field: str, limit: int = 10) -> list[dict]:
    return list(qs.values(field).annotate(count=Count("id")).order_by("-count", field)[:limit])


def _requester_rows(qs, limit: int = 20) -> list[dict]:
    rows = (
        qs.exclude(requester_username="")
        .values("requester_id", "requester_username", "requester_display")
        .annotate(count=Count("id"), pending=Count("id", filter=Q(handled_status=ApiAbnormalResponseLog.STATUS_PENDING)))
        .order_by("-count", "requester_username")[:limit]
    )
    result = []
    for row in rows:
        display_name = (
            row["requester_display"]
            or row["requester_username"]
            or "未知请求人"
        )
        result.append({**row, "requester_name": display_name, "count": int(row["count"] or 0), "pending": int(row["pending"] or 0)})
    return result


class ApiAbnormalResponseLogListView(ListAPIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "abnormal-request:read"
    serializer_class = ApiAbnormalResponseLogSerializer
    pagination_class = ApiAbnormalResponsePagination

    def get_queryset(self):
        return _filtered_abnormal_queryset(self.request.query_params)


class ApiAbnormalResponseLogDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "abnormal-request:read"
    queryset = ApiAbnormalResponseLog.objects.all()
    serializer_class = ApiAbnormalResponseLogSerializer


class ApiAbnormalResponseStatsView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "abnormal-request:read"

    def get(self, request: Request) -> Response:
        qs = _filtered_abnormal_queryset(request.query_params)
        total = qs.count()
        pending = qs.filter(handled_status=ApiAbnormalResponseLog.STATUS_PENDING).count()
        processing = qs.filter(handled_status=ApiAbnormalResponseLog.STATUS_PROCESSING).count()
        resolved = qs.filter(handled_status=ApiAbnormalResponseLog.STATUS_RESOLVED).count()
        ignored = qs.filter(handled_status=ApiAbnormalResponseLog.STATUS_IGNORED).count()
        avg_duration = qs.aggregate(value=Avg("duration_ms"))["value"] or 0
        return Response(
            {
                "total": total,
                "pending": pending,
                "processing": processing,
                "resolved": resolved,
                "ignored": ignored,
                "handled_rate": round((resolved + ignored) / total * 100, 2) if total else 0,
                "avg_duration_ms": round(float(avg_duration), 2),
                "by_status_code": _count_rows(qs, "status_code"),
                "by_path": _count_rows(qs, "path"),
                "by_method": _count_rows(qs, "method"),
                "by_reason_types": _count_rows(qs, "reason_types"),
                "by_handled_status": _count_rows(qs, "handled_status"),
                "by_requester": _requester_rows(qs),
                "by_day": list(
                    qs.annotate(day=TruncDate("requested_at"))
                    .values("day")
                    .annotate(count=Count("id"), pending=Count("id", filter=Q(handled_status=ApiAbnormalResponseLog.STATUS_PENDING)))
                    .order_by("day")
                ),
                "recent_pending": ApiAbnormalResponseLogSerializer(qs.filter(handled_status=ApiAbnormalResponseLog.STATUS_PENDING)[:10], many=True).data,
            }
        )


class ApiAbnormalResponseHandleView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "abnormal-request:handle"

    def post(self, request: Request, pk: int) -> Response:
        item = get_object_or_404(ApiAbnormalResponseLog, pk=pk)
        serializer = ApiAbnormalResponseHandleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        item.handled_status = serializer.validated_data["handled_status"]
        item.handled_note = serializer.validated_data.get("handled_note", item.handled_note)
        item.handled_by_id = getattr(user, "id", None)
        item.handled_by_username = getattr(user, "username", "") or ""
        item.handled_at = timezone.now()
        item.save(update_fields=["handled_status", "handled_note", "handled_by_id", "handled_by_username", "handled_at", "updated_at"])
        return Response(ApiAbnormalResponseLogSerializer(item).data)
