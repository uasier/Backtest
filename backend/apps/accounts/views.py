from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.permissions import services as permission_services
from apps.permissions.drf import HasPermissionCode

from . import services
from .authentication import LOGIN_EXPIRED_MESSAGE, stamp_token_identity, validate_refresh_token_identity
from .models import User
from .serializers import (
    BootstrapAdminSerializer,
    ChangePasswordSerializer,
    LoginSerializer,
    ManagedUserPasswordResetSerializer,
    ManagedUserSerializer,
    ManagedUserUpsertSerializer,
    MeUpdateSerializer,
    RegisterSerializer,
    RegistrationApprovalSerializer,
    UserSerializer,
)


class LoginView(APIView):
    """使用本地用户名和密码签发 JWT。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(services.build_login_result(serializer.validated_data["user"]))


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            {
                "approval_status": User.ApprovalStatus.PENDING,
                "detail": "注册成功，请等待管理员审批",
                "ok": True,
            },
            status=status.HTTP_201_CREATED,
        )


class SetupStatusView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        return Response(services.account_setup_status())


class BootstrapAdminView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        serializer = BootstrapAdminSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        return Response(
            {
                "detail": "首位管理员创建成功，请登录",
                "ok": True,
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class RefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        token = request.data.get("refresh")
        if not token:
            return Response({"detail": "refresh 字段必填"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            refresh = RefreshToken(token)
            user = validate_refresh_token_identity(refresh)
            access = stamp_token_identity(refresh.access_token, user)
            return Response({"access": str(access)})
        except TokenError:
            return Response(
                {"detail": LOGIN_EXPIRED_MESSAGE, "code": "login_expired"},
                status=status.HTTP_401_UNAUTHORIZED,
            )


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        token = request.data.get("refresh")
        if token:
            try:
                RefreshToken(token).blacklist()
            except TokenError:
                pass
        return Response({"ok": True})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response(UserSerializer(request.user).data)

    def patch(self, request: Request) -> Response:
        user = request.user
        serializer = MeUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated_fields = []
        for field, value in serializer.validated_data.items():
            setattr(user, field, value)
            updated_fields.append(field)
        if updated_fields:
            user.save(update_fields=updated_fields)
        return Response(UserSerializer(user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.change_password(request.user, serializer.validated_data["new_password"])
        return Response({"ok": True})


def _positive_int(value, *, default: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return min(max(parsed, 1), maximum)


def _query_bool(value: str) -> bool | None:
    normalized = str(value or "").strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return None


def _paginate_users(request: Request, rows) -> dict:
    page = _positive_int(request.query_params.get("page"), default=1, maximum=100000)
    page_size = _positive_int(
        request.query_params.get("pageSize") or request.query_params.get("page_size"),
        default=20,
        maximum=100,
    )
    start = (page - 1) * page_size
    total = rows.count() if hasattr(rows, "model") else len(rows)
    return {
        "count": total,
        "next": None,
        "previous": None,
        "results": ManagedUserSerializer(rows[start : start + page_size], many=True).data,
    }


def _requested_user_update_keys(data) -> set[str]:
    return {
        key
        for key in data.keys()
        if key in set(ManagedUserUpsertSerializer.USER_FIELDS) | {"password"}
    }


class ManagedUserListView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_map = {"GET": "system:user:list", "POST": "system:user:create"}

    def get(self, request: Request) -> Response:
        queryset = User.objects.order_by("-date_joined", "-id")
        keyword = (request.query_params.get("q") or request.query_params.get("search") or "").strip()
        if keyword:
            queryset = queryset.filter(
                Q(username__icontains=keyword)
                | Q(email__icontains=keyword)
                | Q(first_name__icontains=keyword)
                | Q(last_name__icontains=keyword)
            )
        for field in ("is_active", "is_staff"):
            parsed = _query_bool(request.query_params.get(field, ""))
            if parsed is not None:
                queryset = queryset.filter(**{field: parsed})
        approval_status = request.query_params.get("approval_status", "").strip()
        if approval_status in User.ApprovalStatus.values:
            queryset = queryset.filter(approval_status=approval_status)
        role = request.query_params.get("role", "").strip()
        if role:
            queryset = [user for user in queryset if role in services.effective_roles(user)]
        return Response(_paginate_users(request, queryset))

    @transaction.atomic
    def post(self, request: Request) -> Response:
        serializer = ManagedUserUpsertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role_codes = serializer.validated_data.get("role_codes")
        if role_codes is not None:
            permission_services.require_permission(request.user, "system:user-role:write")
        user = serializer.save()
        user.approval_status = User.ApprovalStatus.APPROVED
        user.reviewed_at = timezone.now()
        user.reviewed_by = request.user
        user.save(update_fields=["approval_status", "reviewed_at", "reviewed_by"])
        if role_codes is None:
            services.ensure_member_role_assignment(user)
        else:
            permission_services.assign_roles_to_user(
                user=user,
                role_codes=role_codes,
                operator=request.user,
            )
        return Response(ManagedUserSerializer(user).data, status=status.HTTP_201_CREATED)


class ManagedUserDetailView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_map = {
        "GET": "system:user:list",
        "PATCH": ["system:user:update", "system:user:status", "system:user-role:write"],
        "PUT": ["system:user:update", "system:user:status", "system:user-role:write"],
    }

    @staticmethod
    def get_object(user_id: int):
        return get_object_or_404(User, id=user_id)

    def get(self, request: Request, user_id: int) -> Response:
        return Response(ManagedUserSerializer(self.get_object(user_id)).data)

    def put(self, request: Request, user_id: int) -> Response:
        return self._update(request, user_id, partial=False)

    def patch(self, request: Request, user_id: int) -> Response:
        return self._update(request, user_id, partial=True)

    @transaction.atomic
    def _update(self, request: Request, user_id: int, *, partial: bool) -> Response:
        user = self.get_object(user_id)
        self._check_update_permissions(request, user)
        serializer = ManagedUserUpsertSerializer(user, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        role_codes = serializer.validated_data.get("role_codes")
        user = serializer.save()
        if role_codes is not None:
            permission_services.assign_roles_to_user(
                user=user,
                role_codes=role_codes,
                operator=request.user,
            )
        return Response(ManagedUserSerializer(user).data)

    @staticmethod
    def _check_update_permissions(request: Request, target_user: User) -> None:
        from rest_framework.exceptions import ValidationError

        requested_keys = _requested_user_update_keys(request.data)
        role_requested = "role_codes" in request.data
        password_requested = bool(request.data.get("password"))
        if target_user.pk == request.user.pk and request.data.get("is_active") is False:
            raise ValidationError({"is_active": "不能停用当前登录账号"})
        if target_user.pk == request.user.pk and role_requested:
            raise ValidationError({"role_codes": "不能在用户管理中修改自己的角色"})
        # 超级管理员账号只能由超级管理员修改，防止普通管理员借改密码/改用户名完成账号接管。
        if target_user.is_superuser and not request.user.is_superuser:
            raise ValidationError("仅超级管理员可以修改超级管理员账号")
        if requested_keys == {"is_active"}:
            permission_services.require_permission(request.user, "system:user:status")
        elif requested_keys:
            permission_services.require_permission(request.user, "system:user:update")
        if role_requested:
            permission_services.require_permission(request.user, "system:user-role:write")
        if password_requested:
            permission_services.require_permission(request.user, "system:user:password:reset")


class ManagedUserPasswordResetView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "system:user:password:reset"

    def post(self, request: Request, user_id: int) -> Response:
        from rest_framework.exceptions import ValidationError

        user = get_object_or_404(User, id=user_id)
        # 与用户管理更新入口保持同一防线：普通管理员不能重置超级管理员密码。
        if user.is_superuser and not request.user.is_superuser:
            raise ValidationError("仅超级管理员可以重置超级管理员的密码")
        serializer = ManagedUserPasswordResetSerializer(data=request.data, context={"user": user})
        serializer.is_valid(raise_exception=True)
        services.change_password(user, serializer.validated_data["new_password"])
        return Response(ManagedUserSerializer(user).data)


class ManagedUserApprovalView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "system:user:approval"

    def put(self, request: Request, user_id: int) -> Response:
        user = get_object_or_404(User, id=user_id)
        serializer = RegistrationApprovalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reviewed = services.review_registration(
            operator=request.user,
            user=user,
            approval_status=serializer.validated_data["approval_status"],
        )
        return Response(ManagedUserSerializer(reviewed).data)
