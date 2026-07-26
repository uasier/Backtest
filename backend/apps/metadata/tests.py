from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.metadata.views import _filter_menu_by_permissions
from apps.permissions import services as permission_services


def _menu_names(menus):
    names = []
    for item in menus:
        names.append(item["name"])
        names.extend(_menu_names(item.get("children") or []))
    return names


class MetadataApiTests(TestCase):
    def setUp(self) -> None:
        permission_services.ensure_builtin_permissions()
        self.client = APIClient()

    def test_admin_menu_contains_permission_management(self):
        user = get_user_model().objects.create(username="admin", role="admin")
        self.client.force_authenticate(user=user)

        resp = self.client.get("/api/menu/all")

        self.assertEqual(resp.status_code, 200)
        menu_names = _menu_names(resp.data)
        top_level_names = [item["name"] for item in resp.data]
        self.assertEqual(
            top_level_names,
            [
                "KlineMarket",
                "GridBacktest",
                "DipBuyBacktest",
                "PositionLossBacktest",
                "DrawdownBuyBacktest",
                "DrawdownAnalysis",
                "TradingFeeSettings",
                "System",
            ],
        )
        self.assertIn("KlineMarket", menu_names)
        self.assertIn("GridBacktest", menu_names)
        self.assertIn("DipBuyBacktest", menu_names)
        self.assertIn("PositionLossBacktest", menu_names)
        self.assertIn("DrawdownBuyBacktest", menu_names)
        self.assertIn("DrawdownAnalysis", menu_names)
        self.assertIn("TradingFeeSettings", menu_names)
        self.assertIn("System", menu_names)
        self.assertIn("UserManage", menu_names)
        self.assertIn("PermissionManage", menu_names)
        system_menu = next(item for item in resp.data if item["name"] == "System")
        self.assertEqual(system_menu["redirect"], "/system/users")

    def test_member_menu_contains_default_market_and_backtest_pages(self):
        user = get_user_model().objects.create(username="member", role="member")
        self.client.force_authenticate(user=user)

        resp = self.client.get("/api/menu/all")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            [item["name"] for item in resp.data],
            [
                "KlineMarket",
                "GridBacktest",
                "DipBuyBacktest",
                "PositionLossBacktest",
                "DrawdownBuyBacktest",
                "DrawdownAnalysis",
                "TradingFeeSettings",
            ],
        )

    def test_access_codes_use_role(self):
        user = get_user_model().objects.create(username="admin", role="admin")
        self.client.force_authenticate(user=user)

        resp = self.client.get("/api/auth/access-codes/")

        self.assertEqual(resp.status_code, 200)
        self.assertIn("system:permission:manage", resp.data)

    def test_super_admin_access_codes_include_super_admin_marker(self):
        user = get_user_model().objects.create(username="root", is_superuser=True)
        self.client.force_authenticate(user=user)

        resp = self.client.get("/api/auth/access-codes/")

        self.assertEqual(resp.status_code, 200)
        self.assertIn("system:super-admin", resp.data)

    def test_dicts_are_empty_in_account_permission_foundation(self):
        user = get_user_model().objects.create(username="admin", role="admin")
        self.client.force_authenticate(user=user)

        list_resp = self.client.get("/api/dicts/")
        detail_resp = self.client.get("/api/dicts/project.state/")

        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list_resp.data, {"count": 0, "results": []})
        self.assertEqual(detail_resp.status_code, 404)

    def test_menu_filter_accepts_permission_code_arrays(self):
        menus = [
            {
                "name": "System",
                "path": "/system",
                "meta": {"permissionCode": ["system:user-role:list", "system:permission:manage"]},
                "children": [
                    {
                        "name": "PermissionManage",
                        "path": "/system/permissions",
                        "component": "system/permissions/index",
                        "meta": {"permissionCode": ["system:permission:manage", "system:user-role:list"]},
                    }
                ],
            },
        ]

        filtered = _filter_menu_by_permissions(menus, {"system:user-role:list"})

        self.assertEqual([item["name"] for item in filtered], ["System"])
        self.assertEqual([item["name"] for item in filtered[0]["children"]], ["PermissionManage"])
