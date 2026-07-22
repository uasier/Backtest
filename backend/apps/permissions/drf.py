from rest_framework.permissions import BasePermission

from apps.permissions import services


class HasPermissionCode(BasePermission):
    """按视图声明的权限码校验接口访问权限。"""

    def has_permission(self, request, view) -> bool:
        permission_resolver = getattr(view, "get_permission_codes", None)
        if callable(permission_resolver):
            code = permission_resolver(request.method)
        else:
            permission_map = getattr(view, "permission_map", None)
            if permission_map is not None:
                method = "GET" if request.method == "HEAD" else request.method
                code = permission_map.get(method)
            else:
                code = getattr(view, "permission_code", None)

        if isinstance(code, (list, tuple, set)):
            return services.has_any_permission(request.user, code)

        return services.has_permission(request.user, code)
