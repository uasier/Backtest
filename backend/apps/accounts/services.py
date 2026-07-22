from __future__ import annotations

import re

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import AccountBootstrapState
from apps.accounts.passwords import account_password_errors

User = get_user_model()

ROLE_SUPER_ADMIN = "super_admin"
ROLE_ADMIN = "admin"
ROLE_MEMBER = "member"
VALID_PERMISSION_ROLES = {ROLE_SUPER_ADMIN, ROLE_ADMIN, ROLE_MEMBER}
USERNAME_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{2,19}$")


def normalize_permission_role(role: str | None) -> str:
    """将历史角色别名归一化为当前 RBAC 角色编码。"""

    if role == "superuser":
        return ROLE_SUPER_ADMIN
    if role == "user":
        return ROLE_MEMBER
    return role if role in VALID_PERMISSION_ROLES else ROLE_MEMBER


def ensure_member_role_assignment(user: User) -> User:
    """为没有 RBAC 授权的新账号补充默认成员角色。"""

    if not user or not getattr(user, "pk", None):
        return user
    from apps.permissions import services as permission_services
    from apps.permissions.models import UserRoleAssignment

    if not UserRoleAssignment.objects.filter(account_user=user).exists():
        permission_services.assign_roles_to_user(
            user=user,
            role_codes=[ROLE_MEMBER],
            source=UserRoleAssignment.SOURCE_DEFAULT,
        )
    return user


def effective_role(user: User) -> str:
    from apps.permissions import services as permission_services

    return permission_services.effective_role(user)


def effective_roles(user: User) -> list[str]:
    from apps.permissions import services as permission_services

    return permission_services.get_user_role_codes(user)


def _refresh_token_without_outstanding_write(user: User):
    """登录只签发 refresh，登出拉黑时再按需创建 outstanding token。"""

    from rest_framework_simplejwt.tokens import RefreshToken, Token

    from apps.accounts.authentication import stamp_token_identity

    return stamp_token_identity(Token.for_user.__func__(RefreshToken, user), user)


def _primary_role_from_roles(roles: list[str]) -> str:
    if ROLE_SUPER_ADMIN in roles:
        return ROLE_SUPER_ADMIN
    if ROLE_ADMIN in roles:
        return ROLE_ADMIN
    return roles[0] if roles else ROLE_MEMBER


def build_login_result(user: User) -> dict:
    """构造账号密码登录后的 JWT、用户与权限数据。"""

    from apps.accounts.authentication import stamp_token_identity
    from apps.accounts.serializers import UserSerializer
    from apps.permissions import services as permission_services

    refresh = _refresh_token_without_outstanding_write(user)
    access = str(stamp_token_identity(refresh.access_token, user))
    roles = permission_services.get_user_role_codes(user)
    role = _primary_role_from_roles(roles)
    access_codes = permission_services.get_cached_user_permission_codes(user, role_codes=roles)
    display_name = user.get_full_name() or user.username
    return {
        "accessCodes": access_codes,
        "token": access,
        "username": user.username,
        "name": display_name,
        "access": access,
        "refresh": str(refresh),
        "user": UserSerializer(
            user,
            context={"role": role, "role_user_id": user.pk, "roles": roles},
        ).data,
    }


def login(username: str, password: str) -> User:
    """验证本地用户名与密码。"""

    user = User.objects.filter(username=(username or "").strip()).first()
    if user is None or not user.check_password(password):
        raise serializers.ValidationError("用户名或密码错误", code="bad_credentials")
    return user


def _validated_local_credentials(username: str, password: str) -> tuple[str, User]:
    """统一校验网页注册和首管理员初始化使用的账号凭据。"""

    normalized = (username or "").strip()
    if not normalized or not password:
        raise serializers.ValidationError("请输入用户名和密码")
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise serializers.ValidationError("用户名需以字母开头，3-20位字母数字下划线")
    if User.objects.filter(username=normalized).exists():
        raise serializers.ValidationError("该用户名已注册")

    user = User(username=normalized)
    password_errors = account_password_errors(password, user=user)
    if password_errors:
        raise serializers.ValidationError({"password": password_errors})
    return normalized, user


def account_setup_status() -> dict[str, bool]:
    """返回公开认证页所需的初始化和注册开关。"""

    requires_admin_setup = not User.objects.exists()
    return {
        "registration_enabled": not requires_admin_setup,
        "requires_admin_setup": requires_admin_setup,
    }


@transaction.atomic
def bootstrap_initial_admin(username: str, password: str) -> User:
    """仅在空用户表中创建首位已审批的本地超级管理员。"""

    locked = AccountBootstrapState.objects.filter(pk=1).update(touched_at=timezone.now())
    if locked != 1:
        raise serializers.ValidationError("账号初始化状态缺失，请先执行数据库迁移")
    if User.objects.exists():
        raise serializers.ValidationError("系统已完成管理员初始化", code="setup_completed")
    normalized, user = _validated_local_credentials(username, password)
    user.username = normalized
    user.role = ROLE_SUPER_ADMIN
    user.is_active = True
    user.is_staff = True
    user.is_superuser = True
    user.approval_status = User.ApprovalStatus.APPROVED
    user.reviewed_at = timezone.now()
    user.set_password(password)
    user.save()
    user.reviewed_by = user
    user.save(update_fields=["reviewed_by"])

    from apps.permissions import services as permission_services

    permission_services.assign_roles_to_user(
        user=user,
        role_codes=[ROLE_SUPER_ADMIN],
        operator=user,
    )
    return user


@transaction.atomic
def register(username: str, password: str) -> User:
    """创建需要管理员审批的本地成员账号。"""

    if not User.objects.exists():
        raise serializers.ValidationError("系统尚未初始化，请先创建管理员", code="setup_required")
    normalized, user = _validated_local_credentials(username, password)

    user.username = normalized
    user.role = ROLE_MEMBER
    user.approval_status = User.ApprovalStatus.PENDING
    user.reviewed_at = None
    user.reviewed_by = None
    user.set_password(password)
    user.save()
    ensure_member_role_assignment(user)
    return user


@transaction.atomic
def review_registration(*, operator: User, user: User, approval_status: str) -> User:
    """审批公开注册账号，已批准账号改由启停功能管理。"""

    user = User.objects.select_for_update().get(pk=user.pk)
    if user.is_superuser:
        raise serializers.ValidationError("不能修改超级管理员的注册审批状态")
    if approval_status == User.ApprovalStatus.REJECTED and user.approval_status == User.ApprovalStatus.APPROVED:
        raise serializers.ValidationError("已批准账号请使用停用功能管理")

    user.approval_status = approval_status
    user.reviewed_at = timezone.now()
    user.reviewed_by = operator
    user.save(update_fields=["approval_status", "reviewed_at", "reviewed_by"])
    return user


@transaction.atomic
def change_password(user: User, new_password: str) -> None:
    """校验并更新本地账号密码。"""

    if not new_password:
        raise serializers.ValidationError("请输入新密码")
    password_errors = account_password_errors(new_password, user=user)
    if password_errors:
        raise serializers.ValidationError({"new_password": password_errors})
    user.set_password(new_password)
    user.save(update_fields=["password"])
