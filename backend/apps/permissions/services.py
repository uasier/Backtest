from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Iterable

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.common.cache_versioning import app_cache, build_versioned_cache_key, bump_cache_version
from apps.permissions.builtin_permissions import (
    BUILTIN_PERMISSIONS,
    BUILTIN_ROLES,
    DEFAULT_ROLE_PERMISSIONS,
    REMOVED_BUILTIN_PERMISSION_CODES,
    REMOVED_BUILTIN_ROLE_CODES,
    ROLE_ADMIN,
    ROLE_MEMBER,
    ROLE_PRIORITY,
    ROLE_SUPER_ADMIN,
    split_permission_code,
)
from apps.permissions.models import (
    PermissionItem,
    PermissionRole,
    PermissionSubjectAssignment,
    RolePermission,
    UserRoleAssignment,
)

User = get_user_model()

BUILTIN_RECORDS_CACHE_TTL_SECONDS = 60.0
PERMISSION_CACHE_VERSION_KEY = "permissions:version"
USER_PERMISSION_CODES_CACHE_TTL_SECONDS = 300
_builtin_records_checked_at = 0.0


def _builtin_record_counts() -> dict:
    return {"permissions": len(BUILTIN_PERMISSIONS), "roles": len(BUILTIN_ROLES)}


def clear_permission_runtime_cache() -> None:
    global _builtin_records_checked_at
    _builtin_records_checked_at = 0.0
    bump_permission_cache_version()


def bump_permission_cache_version() -> int:
    return bump_cache_version(PERMISSION_CACHE_VERSION_KEY)


def _schedule_permission_cache_invalidation() -> None:
    if connection.in_atomic_block:
        transaction.on_commit(bump_permission_cache_version)
    else:
        bump_permission_cache_version()


def _builtin_records_cache_hit() -> bool:
    if connection.in_atomic_block or not _builtin_records_checked_at:
        return False
    return time.monotonic() - _builtin_records_checked_at <= BUILTIN_RECORDS_CACHE_TTL_SECONDS


def _mark_builtin_records_cache_ready() -> None:
    global _builtin_records_checked_at
    if not connection.in_atomic_block:
        _builtin_records_checked_at = time.monotonic()


def normalize_role_code(role: str | None) -> str:
    if role == "superuser":
        return ROLE_SUPER_ADMIN
    if role == "user":
        return ROLE_MEMBER
    return role or ROLE_MEMBER


def role_sort_key(code: str) -> tuple[int, str]:
    try:
        return ROLE_PRIORITY.index(code), code
    except ValueError:
        return len(ROLE_PRIORITY), code


def unique_role_codes(codes: Iterable[str]) -> list[str]:
    ordered = OrderedDict()
    for code in sorted((normalize_role_code(item) for item in codes if item), key=role_sort_key):
        ordered[code] = None
    return list(ordered.keys())


def current_user_key(user) -> str:
    if not user or not getattr(user, "is_authenticated", False):
        return ""
    return str(getattr(user, "username", "") or "")


def is_builtin_super_admin(user) -> bool:
    return bool(user and getattr(user, "is_authenticated", False) and getattr(user, "is_superuser", False))


def _has_all_builtin_records() -> bool:
    role_codes = [item["code"] for item in BUILTIN_ROLES]
    permission_codes = [item["code"] for item in BUILTIN_PERMISSIONS]
    return PermissionRole.objects.filter(code__in=role_codes).count() == len(
        role_codes
    ) and PermissionItem.objects.filter(code__in=permission_codes).count() == len(permission_codes)


def _disable_removed_builtin_permissions() -> None:
    current_codes = {item["code"] for item in BUILTIN_PERMISSIONS}
    removed = PermissionItem.objects.filter(enabled=True).filter(
        Q(code__in=REMOVED_BUILTIN_PERMISSION_CODES) | Q(is_builtin=True)
    ).exclude(code__in=current_codes)
    if removed.exists():
        RolePermission.objects.filter(permission__in=removed).delete()
        removed.update(enabled=False)


def _disable_removed_builtin_roles() -> None:
    removed = PermissionRole.objects.filter(code__in=REMOVED_BUILTIN_ROLE_CODES, enabled=True)
    if removed.exists():
        RolePermission.objects.filter(role__in=removed).delete()
        removed.update(enabled=False)


def ensure_builtin_permissions(*, sync_defaults: bool = False) -> dict:
    """幂等补齐内置角色和权限点。"""

    if not sync_defaults and _builtin_records_cache_hit():
        return _builtin_record_counts()
    if not sync_defaults and _has_all_builtin_records():
        _mark_builtin_records_cache_ready()
        return _builtin_record_counts()
    result = _sync_builtin_permissions(sync_defaults=sync_defaults)
    _mark_builtin_records_cache_ready()
    return result


@transaction.atomic
def _sync_builtin_permissions(*, sync_defaults: bool = False) -> dict:
    roles = {}
    for item in BUILTIN_ROLES:
        role, _ = PermissionRole.objects.update_or_create(
            code=item["code"],
            defaults={
                "description": item.get("description", ""),
                "enabled": True,
                "is_builtin": True,
                "name": item["name"],
                "sort_order": item.get("sort_order", 1000),
            },
        )
        roles[role.code] = role

    permissions = {}
    created_permission_codes = set()
    for item in BUILTIN_PERMISSIONS:
        module, resource, action = split_permission_code(item["code"])
        permission, created = PermissionItem.objects.update_or_create(
            code=item["code"],
            defaults={
                "action": action,
                "api_method": item.get("method", ""),
                "api_path": item.get("path", ""),
                "component_key": item.get("component_key", ""),
                "description": item.get("description", ""),
                "enabled": True,
                "is_builtin": True,
                "module": module,
                "name": item["name"],
                "page_path": item.get("page_path", ""),
                "parent_code": item.get("parent", ""),
                "permission_type": item.get("type", PermissionItem.TYPE_BUTTON),
                "resource": resource,
                "route_name": item.get("route", ""),
                "sort_order": item.get("order", 1000),
                "ui_action_key": item.get("ui_action_key", ""),
            },
        )
        permissions[permission.code] = permission
        if created:
            created_permission_codes.add(permission.code)

    for role_code, codes in DEFAULT_ROLE_PERMISSIONS.items():
        role = roles.get(role_code)
        if role is None:
            continue
        has_existing_permissions = RolePermission.objects.filter(role=role).exists()
        selected_codes = codes
        if not sync_defaults and has_existing_permissions:
            # 新增内置权限随版本自动补到默认角色，不恢复管理员主动移除的历史权限。
            selected_codes = [code for code in codes if code in created_permission_codes]
        for code in selected_codes:
            permission = permissions.get(code)
            if permission is not None:
                RolePermission.objects.get_or_create(role=role, permission=permission)

    if sync_defaults:
        _disable_removed_builtin_roles()
        _disable_removed_builtin_permissions()
    _schedule_permission_cache_invalidation()
    return _builtin_record_counts()


def _enabled_role_codes(codes: Iterable[str]) -> list[str]:
    ensure_builtin_permissions()
    normalized = [code for code in unique_role_codes(codes) if code not in REMOVED_BUILTIN_ROLE_CODES]
    enabled = set(PermissionRole.objects.filter(code__in=normalized, enabled=True).values_list("code", flat=True))
    return [code for code in normalized if code in enabled]


def get_user_role_codes(user) -> list[str]:
    """返回本地用户全部生效角色编码。"""

    if is_builtin_super_admin(user):
        return [ROLE_SUPER_ADMIN]
    if not user or not getattr(user, "is_authenticated", False):
        return []
    now = timezone.now()
    codes = list(
        UserRoleAssignment.objects.filter(account_user=user, enabled=True, role__enabled=True)
        .exclude(role__code__in=REMOVED_BUILTIN_ROLE_CODES)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .values_list("role__code", flat=True)
    )
    if codes:
        return unique_role_codes(codes)
    return _enabled_role_codes([getattr(user, "role", ROLE_MEMBER)]) or [ROLE_MEMBER]


def effective_role(user) -> str:
    roles = get_user_role_codes(user)
    if ROLE_SUPER_ADMIN in roles:
        return ROLE_SUPER_ADMIN
    if ROLE_ADMIN in roles:
        return ROLE_ADMIN
    return roles[0] if roles else ROLE_MEMBER


def primary_role_from_codes(roles: list[str]) -> str:
    if ROLE_SUPER_ADMIN in roles:
        return ROLE_SUPER_ADMIN
    if ROLE_ADMIN in roles:
        return ROLE_ADMIN
    return roles[0] if roles else ROLE_MEMBER


def _direct_permission_assignment_filter(user) -> Q | None:
    username = current_user_key(user)
    if not username:
        return None
    return Q(
        subject_assignments__subject_type=PermissionSubjectAssignment.TYPE_USER,
        subject_assignments__subject_key=username,
        subject_assignments__enabled=True,
    )


def get_user_permission_codes(user, *, role_codes: list[str] | None = None) -> list[str]:
    ensure_builtin_permissions()
    roles = role_codes if role_codes is not None else get_user_role_codes(user)
    queryset = PermissionItem.objects.filter(enabled=True).exclude(code__in=REMOVED_BUILTIN_PERMISSION_CODES)
    if ROLE_SUPER_ADMIN in roles:
        return list(queryset.order_by("module", "sort_order", "code").values_list("code", flat=True))
    permission_filter = Q(role_permissions__role__code__in=roles, role_permissions__role__enabled=True)
    direct_filter = _direct_permission_assignment_filter(user)
    if direct_filter is not None:
        permission_filter |= direct_filter
    return list(
        queryset.filter(permission_filter)
        .distinct()
        .order_by("module", "sort_order", "code")
        .values_list("code", flat=True)
    )


def get_cached_user_permission_codes(
    user,
    *,
    role_codes: list[str] | None = None,
    timeout: int = USER_PERMISSION_CODES_CACHE_TTL_SECONDS,
) -> list[str]:
    roles = role_codes if role_codes is not None else get_user_role_codes(user)
    key = build_versioned_cache_key(
        "access-codes",
        parts=[str(getattr(user, "pk", "") or "-"), current_user_key(user) or "-", primary_role_from_codes(roles)],
        version_keys=[PERMISSION_CACHE_VERSION_KEY],
    )
    cache = app_cache()
    cached = cache.get(key)
    if isinstance(cached, list):
        return list(cached)
    codes = get_user_permission_codes(user, role_codes=roles)
    cache.set(key, list(codes), timeout)
    return codes


def has_permission(user, code: str) -> bool:
    return bool(code) and (is_builtin_super_admin(user) or code in set(get_user_permission_codes(user)))


def has_any_permission(user, codes: Iterable[str]) -> bool:
    code_list = [code for code in codes if code]
    if not code_list:
        return False
    return is_builtin_super_admin(user) or bool(set(code_list) & set(get_user_permission_codes(user)))


def require_permission(user, code: str) -> None:
    if not has_permission(user, code):
        raise PermissionDenied("无权执行该操作")


def role_permission_codes(role: PermissionRole) -> list[str]:
    if role.code in REMOVED_BUILTIN_ROLE_CODES:
        return []
    if role.code == ROLE_SUPER_ADMIN:
        ensure_builtin_permissions()
        return list(
            PermissionItem.objects.filter(enabled=True)
            .exclude(code__in=REMOVED_BUILTIN_PERMISSION_CODES)
            .values_list("code", flat=True)
        )
    return list(
        PermissionItem.objects.filter(role_permissions__role=role, enabled=True)
        .exclude(code__in=REMOVED_BUILTIN_PERMISSION_CODES)
        .order_by("module", "sort_order", "code")
        .values_list("code", flat=True)
    )


@transaction.atomic
def set_role_permission_codes(role: PermissionRole, permission_codes: list[str]) -> None:
    ensure_builtin_permissions()
    permissions = list(PermissionItem.objects.filter(code__in=permission_codes, enabled=True))
    RolePermission.objects.filter(role=role).delete()
    RolePermission.objects.bulk_create(
        [RolePermission(role=role, permission=permission) for permission in permissions],
        ignore_conflicts=True,
    )
    _schedule_permission_cache_invalidation()


@transaction.atomic
def set_permission_role_codes(permission: PermissionItem, role_codes: list[str]) -> list[str]:
    ensure_builtin_permissions()
    normalized = [code for code in unique_role_codes(role_codes) if code != ROLE_SUPER_ADMIN]
    roles = list(PermissionRole.objects.filter(code__in=normalized, enabled=True))
    role_map = {role.code: role for role in roles}
    selected = [role_map[code] for code in normalized if code in role_map]
    selected_ids = [role.id for role in selected]
    RolePermission.objects.filter(permission=permission).exclude(role__code=ROLE_SUPER_ADMIN).exclude(
        role_id__in=selected_ids
    ).delete()
    RolePermission.objects.bulk_create(
        [RolePermission(role=role, permission=permission) for role in selected],
        ignore_conflicts=True,
    )
    _schedule_permission_cache_invalidation()
    return [role.code for role in selected]


@transaction.atomic
def set_permission_subject_assignments(
    permission: PermissionItem,
    *,
    user_keys: list[str],
    operator=None,
) -> list[PermissionSubjectAssignment]:
    """使用本地用户名保存权限点直授权。"""

    normalized = list(OrderedDict.fromkeys(str(key or "").strip() for key in user_keys if str(key or "").strip()))
    users = {user.username: user for user in User.objects.filter(username__in=normalized)}
    updater = operator if getattr(operator, "is_authenticated", False) else None
    PermissionSubjectAssignment.objects.filter(permission=permission).exclude(subject_key__in=normalized).delete()
    for username in normalized:
        user = users.get(username)
        if user is None:
            continue
        item, created = PermissionSubjectAssignment.objects.update_or_create(
            permission=permission,
            subject_type=PermissionSubjectAssignment.TYPE_USER,
            subject_key=username,
            defaults={
                "enabled": True,
                "subject_name": user.get_full_name() or user.username,
                "updated_by": updater,
            },
        )
        if created and updater is not None:
            item.created_by = updater
            item.save(update_fields=["created_by"])
    _schedule_permission_cache_invalidation()
    return list(PermissionSubjectAssignment.objects.filter(permission=permission, enabled=True))


def roles_by_codes(codes: Iterable[str]) -> list[PermissionRole]:
    ensure_builtin_permissions()
    normalized = [code for code in unique_role_codes(codes) if code not in REMOVED_BUILTIN_ROLE_CODES]
    roles = list(PermissionRole.objects.filter(code__in=normalized, enabled=True))
    role_map = {role.code: role for role in roles}
    return [role_map[code] for code in normalized if code in role_map]


@transaction.atomic
def assign_roles_to_user(
    *,
    user,
    role_codes: list[str],
    operator=None,
    source: str = UserRoleAssignment.SOURCE_MANUAL,
) -> list[str]:
    """保存本地用户多角色授权，并同步主角色字段。"""

    if user is None or not getattr(user, "pk", None):
        raise ValueError("user 不能为空")
    roles = roles_by_codes(role_codes or [ROLE_MEMBER]) or roles_by_codes([ROLE_MEMBER])
    next_codes = [role.code for role in roles]
    updater = operator if getattr(operator, "is_authenticated", False) else None
    UserRoleAssignment.objects.filter(account_user=user).exclude(role__code__in=next_codes).delete()
    for role in roles:
        assignment, created = UserRoleAssignment.objects.update_or_create(
            account_user=user,
            role=role,
            defaults={
                "enabled": True,
                "source": source,
                "updated_by": updater,
                "user_key": user.username,
            },
        )
        if created and updater is not None:
            assignment.created_by = updater
            assignment.save(update_fields=["created_by"])
    primary = primary_role_from_codes(next_codes)
    if user.role != primary:
        user.role = primary
        user.save(update_fields=["role"])
    _schedule_permission_cache_invalidation()
    return get_user_role_codes(user)


def assign_roles_to_user_key(*, user_key: str, role_codes: list[str], operator=None, source=None) -> list[str]:
    """兼容内部调用名称，参数现表示本地用户名。"""

    user = User.objects.filter(username=user_key).first()
    if user is None:
        raise ValueError("本地用户不存在")
    return assign_roles_to_user(
        user=user,
        role_codes=role_codes,
        operator=operator,
        source=source or UserRoleAssignment.SOURCE_MANUAL,
    )


def role_codes_for_user_key(user_key: str) -> list[str]:
    user = User.objects.filter(username=user_key).first()
    return get_user_role_codes(user) if user is not None else []


def permission_items_for_user_key(user_key: str):
    user = User.objects.filter(username=user_key).first()
    if user is None:
        return PermissionItem.objects.none()
    codes = get_user_permission_codes(user)
    return PermissionItem.objects.filter(code__in=codes).order_by("module", "sort_order", "code")
