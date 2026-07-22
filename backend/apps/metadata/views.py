import json
from collections.abc import Iterable
from pathlib import Path
from typing import Optional, Union

from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.permissions import services as permission_services


def _load_menu_definitions() -> list[dict]:
    """读取后端菜单清单，前端路由一致性测试也复用同一份文件。"""

    with Path(__file__).with_name("menu_routes.json").open(encoding="utf-8") as menu_file:
        return json.load(menu_file)


MENU_DEFINITIONS = _load_menu_definitions()


def _permission_code_matched(
    permission_code: Optional[Union[str, Iterable[str]]],
    permission_codes: set[str],
) -> bool:
    if not permission_code:
        return True
    if isinstance(permission_code, str):
        return permission_code in permission_codes
    return any(str(code) in permission_codes for code in permission_code)


def _menu_contains_path(menus: list[dict], path: str) -> bool:
    for menu in menus:
        if menu.get("path") == path or menu.get("redirect") == path:
            return True
        if _menu_contains_path(menu.get("children") or [], path):
            return True
    return False


def _first_accessible_menu_path(menu: dict) -> str:
    children = menu.get("children") or []
    redirect = menu.get("redirect")
    if isinstance(redirect, str) and _menu_contains_path(children, redirect):
        return redirect
    if menu.get("component"):
        return menu.get("path") or ""
    if children:
        return _first_accessible_menu_path(children[0])
    return menu.get("path") or ""


def _filter_menu_by_permissions(menus: list[dict], permission_codes: set[str]) -> list[dict]:
    """按 meta.permissionCode 递归过滤菜单，父级保留可见子菜单。"""

    filtered = []
    for menu in menus:
        meta = menu.get("meta") or {}
        permission_code = meta.get("permissionCode")
        children = _filter_menu_by_permissions(menu.get("children") or [], permission_codes)
        if not _permission_code_matched(permission_code, permission_codes) and not children:
            continue
        if not children and not menu.get("component") and not menu.get("redirect"):
            continue
        next_menu = {**menu}
        if children:
            next_menu["children"] = children
            redirect = next_menu.get("redirect")
            if isinstance(redirect, str) and not _menu_contains_path(children, redirect):
                next_menu["redirect"] = _first_accessible_menu_path(children[0])
        elif "children" in next_menu:
            next_menu.pop("children")
        filtered.append(next_menu)
    return filtered


class MenuAllView(APIView):
    """Vben 后端菜单接口，按 RBAC 权限码过滤可访问菜单。"""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        user_codes = set(permission_services.get_cached_user_permission_codes(request.user))
        return Response(_filter_menu_by_permissions(MENU_DEFINITIONS, user_codes))


class AccessCodesView(APIView):
    """返回当前用户拥有的按钮级和菜单级权限码。"""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response(permission_services.get_cached_user_permission_codes(request.user))


class DictListView(APIView):
    """账号权限基础版不再内置业务字典。"""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response({"count": 0, "results": []})


class DictDetailView(APIView):
    """保留字典接口形态，避免前端基础层请求不存在的路由。"""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, name: str) -> Response:
        return Response({"detail": "字典不存在"}, status=404)
