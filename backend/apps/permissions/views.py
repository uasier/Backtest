from django.contrib.auth import get_user_model
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.permissions import services
from apps.permissions.drf import HasPermissionCode
from apps.permissions.models import (
    PermissionItem,
    PermissionRole,
    PermissionSubjectAssignment,
    RolePermission,
)
from apps.permissions.serializers import (
    PermissionItemSerializer,
    PermissionRoleSerializer,
    PermissionRoleUpdateSerializer,
    PermissionSubjectUpdateSerializer,
    RolePermissionUpdateSerializer,
    UserRoleSaveSerializer,
)

User = get_user_model()


class PermissionPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


def permission_tree(items: list[dict]) -> list[dict]:
    modules = {}
    for item in items:
        module_key = item["module"] or "system"
        module_node = modules.setdefault(
            module_key,
            {"children": [], "key": f"module:{module_key}", "title": module_key},
        )
        module_node["children"].append(
            {
                "code": item["code"],
                "key": item["code"],
                "permission_type": item["permission_type"],
                "title": f"{item['name']}（{item['code']}）",
            }
        )
    return list(modules.values())


def attach_prefetched_role_permission_codes(roles: list[PermissionRole], permission_qs) -> None:
    all_codes = list(permission_qs.values_list("code", flat=True))
    codes_by_role = {role.id: [] for role in roles}
    for role_id, permission_code in (
        RolePermission.objects.filter(role_id__in=codes_by_role, permission__in=permission_qs)
        .order_by("permission__module", "permission__sort_order", "permission__code")
        .values_list("role_id", "permission__code")
    ):
        codes_by_role.setdefault(role_id, []).append(permission_code)
    for role in roles:
        role.prefetched_permission_codes = (
            all_codes if role.code == services.ROLE_SUPER_ADMIN else codes_by_role.get(role.id, [])
        )


def permission_matrix_payload() -> dict:
    services.ensure_builtin_permissions()
    permission_qs = PermissionItem.objects.filter(enabled=True).exclude(
        code__in=services.REMOVED_BUILTIN_PERMISSION_CODES
    )
    assignments = PermissionSubjectAssignment.objects.filter(enabled=True).order_by(
        "subject_name", "subject_key"
    )
    permissions = permission_qs.prefetch_related(
        Prefetch("subject_assignments", queryset=assignments, to_attr="prefetched_subject_assignments")
    )
    items = PermissionItemSerializer(permissions, many=True).data
    roles = list(PermissionRole.objects.exclude(code__in=services.REMOVED_BUILTIN_ROLE_CODES))
    attach_prefetched_role_permission_codes(roles, permission_qs)
    return {
        "count": len(items),
        "permissions": items,
        "roles": PermissionRoleSerializer(roles, many=True).data,
        "tree": permission_tree(list(items)),
    }


class PermissionRoleListView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_map = {
        "GET": ["system:permission:manage", "system:role:list", "system:user-role:list"],
        "POST": "system:role:create",
    }

    def get(self, request):
        services.ensure_builtin_permissions()
        queryset = PermissionRole.objects.exclude(code__in=services.REMOVED_BUILTIN_ROLE_CODES)
        query = request.query_params.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(code__icontains=query) | Q(name__icontains=query) | Q(description__icontains=query)
            )
        data = PermissionRoleSerializer(queryset, many=True).data
        return Response({"count": len(data), "results": data})

    def post(self, request):
        serializer = PermissionRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = serializer.save(is_builtin=False)
        services.bump_permission_cache_version()
        return Response(PermissionRoleSerializer(role).data, status=status.HTTP_201_CREATED)


class PermissionRoleDetailView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_map = {
        "DELETE": "system:role:delete",
        "GET": ["system:permission:manage", "system:role:list"],
        "PATCH": "system:role:update",
        "PUT": "system:role:update",
    }

    @staticmethod
    def get_object(role_id: int) -> PermissionRole:
        return get_object_or_404(
            PermissionRole.objects.exclude(code__in=services.REMOVED_BUILTIN_ROLE_CODES),
            id=role_id,
        )

    def get(self, request, role_id: int):
        return Response(PermissionRoleSerializer(self.get_object(role_id)).data)

    def put(self, request, role_id: int):
        return self._update(request, role_id, partial=False)

    def patch(self, request, role_id: int):
        return self._update(request, role_id, partial=True)

    def _update(self, request, role_id: int, *, partial: bool):
        role = self.get_object(role_id)
        serializer = PermissionRoleSerializer(role, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        services.bump_permission_cache_version()
        return Response(serializer.data)

    def delete(self, request, role_id: int):
        role = self.get_object(role_id)
        if role.is_builtin:
            return Response({"detail": "内置角色不能删除"}, status=status.HTTP_400_BAD_REQUEST)
        role.delete()
        services.bump_permission_cache_version()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PermissionRolePermissionView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "system:role:permission:write"

    def put(self, request, role_id: int):
        serializer = RolePermissionUpdateSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        role = get_object_or_404(PermissionRole, id=role_id)
        services.set_role_permission_codes(role, serializer.validated_data["permission_codes"])
        return Response(PermissionRoleSerializer(role).data)


class PermissionItemListView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = ["system:permission:manage", "system:permission:list"]

    def get(self, request):
        services.ensure_builtin_permissions()
        queryset = PermissionItem.objects.filter(enabled=True).exclude(
            code__in=services.REMOVED_BUILTIN_PERMISSION_CODES
        )
        query = request.query_params.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(code__icontains=query) | Q(name__icontains=query) | Q(module__icontains=query)
            )
        module = request.query_params.get("module", "").strip()
        if module:
            queryset = queryset.filter(module=module)
        items = PermissionItemSerializer(
            queryset,
            many=True,
            context={"include_subject_assignments": False},
        ).data
        return Response({"count": len(items), "results": items, "tree": permission_tree(list(items))})


class PermissionMatrixView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = ["system:permission:manage", "system:permission-matrix:read"]

    def get(self, request):
        return Response(permission_matrix_payload())


class PermissionItemRoleView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = ["system:role:permission:write", "system:permission-matrix:write"]

    def put(self, request, permission_code: str):
        serializer = PermissionRoleUpdateSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        permission = get_object_or_404(PermissionItem, code=permission_code, enabled=True)
        services.set_permission_role_codes(permission, serializer.validated_data["role_codes"])
        return Response(permission_matrix_payload())


class PermissionItemSubjectView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = ["system:role:permission:write", "system:permission-matrix:write"]

    def put(self, request, permission_code: str):
        serializer = PermissionSubjectUpdateSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        permission = get_object_or_404(PermissionItem, code=permission_code, enabled=True)
        services.set_permission_subject_assignments(
            permission,
            user_keys=serializer.validated_data.get("user_keys", []),
            operator=request.user,
        )
        return Response(permission_matrix_payload())


class PermissionSubjectOptionListView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = ["system:permission:manage", "system:permission-matrix:read"]
    pagination_class = PermissionPagination

    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if not query:
            return Response({"count": 0, "next": None, "previous": None, "results": []})
        queryset = User.objects.filter(
            Q(username__icontains=query)
            | Q(email__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
        ).order_by("username")
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        users = page if page is not None else list(queryset)
        payload = [
            {
                "description": user.email,
                "subject_key": user.username,
                "subject_name": user.get_full_name() or user.username,
                "subject_type": PermissionSubjectAssignment.TYPE_USER,
            }
            for user in users
        ]
        return paginator.get_paginated_response(payload) if page is not None else Response(
            {"count": len(payload), "results": payload}
        )


class PermissionSyncView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "system:permission:sync"

    def post(self, request):
        result = services.ensure_builtin_permissions(sync_defaults=True)
        services.bump_permission_cache_version()
        return Response(result)


def _user_payload(user) -> dict:
    return {
        "email": user.email,
        "role_codes": services.get_user_role_codes(user),
        "status": "active" if user.is_active else "inactive",
        "user_key": user.username,
        "username": user.get_full_name() or user.username,
    }


class UserRoleListView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "system:user-role:list"
    pagination_class = PermissionPagination

    def get(self, request):
        services.ensure_builtin_permissions()
        queryset = User.objects.order_by("username")
        query = request.query_params.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(username__icontains=query)
                | Q(email__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
            )
        role = request.query_params.get("role", "").strip()
        if role:
            user_ids = User.objects.filter(rbac_role_assignments__role__code=role).values_list("id", flat=True)
            queryset = queryset.filter(Q(id__in=user_ids) | Q(role=role)).distinct()
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        users = page if page is not None else list(queryset)
        payload = [_user_payload(user) for user in users]
        return paginator.get_paginated_response(payload) if page is not None else Response(
            {"count": len(payload), "results": payload}
        )


class UserRoleDetailView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "system:user-role:write"

    def put(self, request, user_key: str):
        serializer = UserRoleSaveSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        user = get_object_or_404(User, username=user_key)
        role_codes = services.assign_roles_to_user(
            user=user,
            role_codes=serializer.validated_data["role_codes"],
            operator=request.user,
        )
        payload = _user_payload(user)
        payload["role_codes"] = role_codes
        return Response(payload)


class UserRolePermissionView(APIView):
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code = "system:user-role:list"

    def get(self, request, user_key: str):
        user = get_object_or_404(User, username=user_key)
        user_payload = _user_payload(user)
        permissions = services.permission_items_for_user_key(user_key)
        items = PermissionItemSerializer(
            permissions,
            many=True,
            context={"include_subject_assignments": False},
        ).data
        return Response(
            {
                "count": len(items),
                "permission_codes": [item["code"] for item in items],
                "permissions": items,
                "role_codes": user_payload["role_codes"],
                "user": user_payload,
            }
        )


class PermissionMeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            {
                "permission_codes": services.get_cached_user_permission_codes(request.user),
                "roles": services.get_user_role_codes(request.user),
            }
        )
