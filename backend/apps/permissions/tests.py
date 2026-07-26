from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.permissions import services
from apps.permissions.models import (
    PermissionItem,
    PermissionRole,
    PermissionSubjectAssignment,
    RolePermission,
    UserRoleAssignment,
)


class PermissionServiceTests(TestCase):
    def setUp(self):
        services.ensure_builtin_permissions(sync_defaults=True)
        self.user = User.objects.create_user(username="local_user", password="Local-Strong-2026!")

    def test_default_role_falls_back_to_member(self):
        self.assertEqual(services.get_user_role_codes(self.user), [services.ROLE_MEMBER])

    def test_assign_multiple_roles_uses_local_account(self):
        custom = PermissionRole.objects.create(code="observer", name="观察员")
        codes = services.assign_roles_to_user(
            user=self.user,
            role_codes=[services.ROLE_MEMBER, custom.code],
        )
        self.assertEqual(codes, [services.ROLE_MEMBER, custom.code])
        assignments = UserRoleAssignment.objects.filter(account_user=self.user)
        self.assertEqual(assignments.count(), 2)
        self.assertEqual(set(assignments.values_list("user_key", flat=True)), {"local_user"})

    def test_expired_role_assignment_is_ignored(self):
        role = PermissionRole.objects.get(code=services.ROLE_ADMIN)
        UserRoleAssignment.objects.create(
            account_user=self.user,
            user_key=self.user.username,
            role=role,
            expires_at=timezone.now() - timezone.timedelta(seconds=1),
        )
        self.assertEqual(services.get_user_role_codes(self.user), [services.ROLE_MEMBER])

    def test_all_roles_expired_does_not_fall_back_to_primary_role_field(self):
        # 授权 admin 会把 user.role 同步为 admin；全部授权过期后必须降级为
        # 普通成员，不能借主角色字段让过期角色复活。
        services.assign_roles_to_user(user=self.user, role_codes=[services.ROLE_ADMIN])
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, services.ROLE_ADMIN)
        UserRoleAssignment.objects.filter(account_user=self.user).update(
            expires_at=timezone.now() - timezone.timedelta(seconds=1)
        )
        self.assertEqual(services.get_user_role_codes(self.user), [services.ROLE_MEMBER])

    def test_rename_user_key_moves_direct_grants_and_role_keys(self):
        direct_permission = PermissionItem.objects.create(
            code="custom:rename:read",
            name="改名直授",
            module="custom",
        )
        PermissionSubjectAssignment.objects.create(
            permission=direct_permission,
            subject_key=self.user.username,
            subject_name=self.user.username,
        )
        services.assign_roles_to_user(user=self.user, role_codes=[services.ROLE_MEMBER])

        services.rename_user_key(old_username=self.user.username, new_username="renamed_user")
        self.user.username = "renamed_user"
        self.user.save(update_fields=["username"])

        self.assertTrue(
            PermissionSubjectAssignment.objects.filter(
                permission=direct_permission,
                subject_key="renamed_user",
            ).exists()
        )
        self.assertEqual(
            set(
                UserRoleAssignment.objects.filter(account_user=self.user).values_list(
                    "user_key", flat=True
                )
            ),
            {"renamed_user"},
        )
        self.assertIn("custom:rename:read", services.get_user_permission_codes(self.user))

    def test_role_and_direct_user_permissions_are_combined(self):
        role_permission = PermissionItem.objects.create(
            code="custom:role:read",
            name="角色权限",
            module="custom",
        )
        direct_permission = PermissionItem.objects.create(
            code="custom:direct:read",
            name="直授权限",
            module="custom",
        )
        member = PermissionRole.objects.get(code=services.ROLE_MEMBER)
        RolePermission.objects.create(role=member, permission=role_permission)
        PermissionSubjectAssignment.objects.create(
            permission=direct_permission,
            subject_key=self.user.username,
            subject_name=self.user.username,
        )
        self.assertTrue(
            {"custom:role:read", "custom:direct:read"}.issubset(
                set(services.get_user_permission_codes(self.user))
            )
        )

    def test_subject_assignment_rejects_unknown_local_user(self):
        permission = PermissionItem.objects.create(code="custom:x", name="X", module="custom")
        services.set_permission_subject_assignments(permission, user_keys=["missing"])
        self.assertFalse(PermissionSubjectAssignment.objects.filter(permission=permission).exists())

    def test_new_builtin_permission_is_added_to_existing_default_admin_role(self):
        approval = PermissionItem.objects.get(code="system:user:approval")
        approval.delete()

        with patch.object(services, "_builtin_records_cache_hit", return_value=False):
            services.ensure_builtin_permissions()

        admin = PermissionRole.objects.get(code=services.ROLE_ADMIN)
        self.assertTrue(
            RolePermission.objects.filter(
                role=admin,
                permission__code="system:user:approval",
            ).exists()
        )

    def test_market_kline_permissions_are_default_for_member_and_admin(self):
        for role_code in (services.ROLE_MEMBER, services.ROLE_ADMIN):
            role = PermissionRole.objects.get(code=role_code)
            self.assertEqual(
                set(
                    RolePermission.objects.filter(
                        role=role,
                        permission__code__startswith="market:kline:",
                    ).values_list("permission__code", flat=True)
                ),
                {"market:kline:view", "market:kline:extract"},
            )

    def test_grid_backtest_permissions_are_default_for_member_and_admin(self):
        for role_code in (services.ROLE_MEMBER, services.ROLE_ADMIN):
            role = PermissionRole.objects.get(code=role_code)
            self.assertEqual(
                set(
                    RolePermission.objects.filter(
                        role=role,
                        permission__code__startswith="backtest:grid:",
                    ).values_list("permission__code", flat=True)
                ),
                {"backtest:grid:view", "backtest:grid:run"},
            )

    def test_dip_buy_backtest_permissions_are_default_for_member_and_admin(self):
        for role_code in (services.ROLE_MEMBER, services.ROLE_ADMIN):
            role = PermissionRole.objects.get(code=role_code)
            self.assertEqual(
                set(
                    RolePermission.objects.filter(
                        role=role,
                        permission__code__startswith="backtest:dip-buy:",
                    ).values_list("permission__code", flat=True)
                ),
                {"backtest:dip-buy:view", "backtest:dip-buy:run"},
            )

    def test_position_loss_backtest_permissions_are_default_for_member_and_admin(self):
        for role_code in (services.ROLE_MEMBER, services.ROLE_ADMIN):
            role = PermissionRole.objects.get(code=role_code)
            self.assertEqual(
                set(
                    RolePermission.objects.filter(
                        role=role,
                        permission__code__startswith="backtest:position-loss:",
                    ).values_list("permission__code", flat=True)
                ),
                {"backtest:position-loss:view", "backtest:position-loss:run"},
            )

    def test_drawdown_buy_backtest_permissions_are_default_for_member_and_admin(self):
        for role_code in (services.ROLE_MEMBER, services.ROLE_ADMIN):
            role = PermissionRole.objects.get(code=role_code)
            self.assertEqual(
                set(
                    RolePermission.objects.filter(
                        role=role,
                        permission__code__startswith="backtest:drawdown-buy:",
                    ).values_list("permission__code", flat=True)
                ),
                {"backtest:drawdown-buy:view", "backtest:drawdown-buy:run"},
            )

    def test_drawdown_analysis_permissions_are_default_for_member_and_admin(self):
        for role_code in (services.ROLE_MEMBER, services.ROLE_ADMIN):
            role = PermissionRole.objects.get(code=role_code)
            self.assertEqual(
                set(
                    RolePermission.objects.filter(
                        role=role,
                        permission__code__startswith="backtest:drawdown-analysis:",
                    ).values_list("permission__code", flat=True)
                ),
                {
                    "backtest:drawdown-analysis:view",
                    "backtest:drawdown-analysis:run",
                },
            )

    def test_trading_fee_permissions_are_default_for_member_and_admin(self):
        for role_code in (services.ROLE_MEMBER, services.ROLE_ADMIN):
            role = PermissionRole.objects.get(code=role_code)
            self.assertEqual(
                set(
                    RolePermission.objects.filter(
                        role=role,
                        permission__code__startswith="account:trading-fee:",
                    ).values_list("permission__code", flat=True)
                ),
                {"account:trading-fee:view", "account:trading-fee:update"},
            )


class PermissionApiTests(TestCase):
    def setUp(self):
        services.ensure_builtin_permissions(sync_defaults=True)
        self.client = APIClient()
        self.root = User.objects.create_superuser(username="root", password="Root-Strong-2026!")
        self.member = User.objects.create_user(
            username="member",
            password="Member-Strong-2026!",
            first_name="普通",
            last_name="用户",
            email="member@example.test",
        )

    def test_superuser_can_list_local_user_roles(self):
        self.client.force_authenticate(self.root)
        response = self.client.get("/api/permissions/user-roles/", {"q": "member"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["user_key"], "member")
        self.assertEqual(response.data["results"][0]["email"], "member@example.test")

    def test_user_role_list_pagination_returns_distinct_second_page(self):
        self.client.force_authenticate(self.root)
        for index in range(3):
            User.objects.create_user(username=f"pager_{index}")

        first = self.client.get(
            "/api/permissions/user-roles/",
            {"page": 1, "page_size": 2},
        )
        second = self.client.get(
            "/api/permissions/user-roles/",
            {"page": 2, "page_size": 2},
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["count"], 5)
        self.assertEqual(second.data["count"], 5)
        first_keys = {item["user_key"] for item in first.data["results"]}
        second_keys = {item["user_key"] for item in second.data["results"]}
        self.assertEqual(len(first_keys), 2)
        self.assertEqual(len(second_keys), 2)
        self.assertFalse(first_keys & second_keys)

    def test_superuser_can_assign_role_by_username(self):
        self.client.force_authenticate(self.root)
        response = self.client.put(
            "/api/permissions/user-roles/member/",
            {"role_codes": [services.ROLE_ADMIN]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["role_codes"], [services.ROLE_ADMIN])

    def test_subject_options_only_return_local_users(self):
        self.client.force_authenticate(self.root)
        response = self.client.get("/api/permissions/subjects/", {"q": "普通"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["subject_type"], "user")
        self.assertEqual(response.data["results"][0]["subject_key"], "member")

    def test_member_without_management_permission_is_denied(self):
        self.client.force_authenticate(self.member)
        response = self.client.get("/api/permissions/roles/")
        self.assertEqual(response.status_code, 403)
