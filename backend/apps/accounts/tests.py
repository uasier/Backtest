from io import StringIO

from django.core.exceptions import FieldDoesNotExist
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import AccountBootstrapState, User
from apps.permissions import services as permission_services
from apps.permissions.models import UserRoleAssignment


class PasswordAuthenticationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="alice",
            password="Strong-Password-2026!",
            first_name="爱丽丝",
        )
        services.ensure_member_role_assignment(self.user)

    def test_password_login_returns_tokens_local_profile_and_member_role(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "alice", "password": "Strong-Password-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["access"])
        self.assertTrue(response.data["refresh"])
        self.assertEqual(response.data["user"]["username"], "alice")
        self.assertEqual(response.data["user"]["display_name"], "爱丽丝")
        self.assertEqual(response.data["user"]["roles"], [permission_services.ROLE_MEMBER])

    def test_password_login_rejects_wrong_password(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "alice", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_password_login_rejects_disabled_user(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        response = self.client.post(
            "/api/auth/login/",
            {"username": "alice", "password": "Strong-Password-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("账户已被禁用", str(response.data))

    def test_existing_tokens_are_rejected_after_approval_is_revoked(self):
        logged_in = self.client.post(
            "/api/auth/login/",
            {"username": "alice", "password": "Strong-Password-2026!"},
            format="json",
        )
        self.user.approval_status = User.ApprovalStatus.PENDING
        self.user.save(update_fields=["approval_status"])

        refreshed = self.client.post(
            "/api/auth/refresh/",
            {"refresh": logged_in.data["refresh"]},
            format="json",
        )
        self.assertEqual(refreshed.status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {logged_in.data['access']}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_me_requires_authentication_and_returns_local_fields(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], "alice")
        self.assertEqual(response.data["display_name"], "爱丽丝")
        self.assertNotIn("adb_port", response.data)
        with self.assertRaises(FieldDoesNotExist):
            User._meta.get_field("adb_port")

    def test_patch_me_updates_local_fields(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            "/api/auth/me/",
            {"first_name": "小爱", "last_name": "张", "email": "alice@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "小爱")
        self.assertEqual(self.user.last_name, "张")
        self.assertEqual(self.user.email, "alice@example.com")

    def test_patch_me_rejects_invalid_email_and_types(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            "/api/auth/me/",
            {"email": "not-an-email"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data)

        response = self.client.patch(
            "/api/auth/me/",
            {"first_name": "x" * 151},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("first_name", response.data)

    def test_change_password_applies_standard_policy(self):
        self.client.force_authenticate(self.user)
        weak = self.client.post("/api/auth/change-password/", {"new_password": "123"}, format="json")
        self.assertEqual(weak.status_code, 400)
        ok = self.client.post(
            "/api/auth/change-password/",
            {"new_password": "Another-Strong-Password-2026!"},
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Another-Strong-Password-2026!"))


class RegistrationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser(
            username="root",
            password="Root-Strong-Password-2026!",
        )

    def test_register_creates_pending_password_user_and_default_role(self):
        response = self.client.post(
            "/api/auth/register/",
            {"username": "new_user", "password": "Register-Strong-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["approval_status"], User.ApprovalStatus.PENDING)
        user = User.objects.get(username="new_user")
        self.assertTrue(user.check_password("Register-Strong-2026!"))
        self.assertEqual(user.approval_status, User.ApprovalStatus.PENDING)
        self.assertEqual(permission_services.get_user_role_codes(user), [permission_services.ROLE_MEMBER])
        login = self.client.post(
            "/api/auth/login/",
            {"username": "new_user", "password": "Register-Strong-2026!"},
            format="json",
        )
        self.assertEqual(login.status_code, 400)
        self.assertIn("待管理员审批", str(login.data))

    def test_register_rejects_duplicate_username(self):
        User.objects.create_user(username="taken", password="Taken-Strong-2026!")
        response = self.client.post(
            "/api/auth/register/",
            {"username": "taken", "password": "Other-Strong-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_rejected_registration_cannot_login(self):
        user = services.register("rejected_user", "Rejected-Strong-2026!")
        user.approval_status = User.ApprovalStatus.REJECTED
        user.save(update_fields=["approval_status"])
        response = self.client.post(
            "/api/auth/login/",
            {"username": "rejected_user", "password": "Rejected-Strong-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("注册申请已被拒绝", str(response.data))


class InitialAdminSetupTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_empty_system_requires_setup_and_rejects_regular_registration(self):
        status_response = self.client.get("/api/auth/setup-status/")
        self.assertEqual(
            status_response.data,
            {"registration_enabled": False, "requires_admin_setup": True},
        )
        register_response = self.client.post(
            "/api/auth/register/",
            {"username": "member", "password": "Member-Strong-2026!"},
            format="json",
        )
        self.assertEqual(register_response.status_code, 400)
        self.assertFalse(User.objects.exists())

    def test_bootstrap_creates_only_initial_approved_super_admin(self):
        created = self.client.post(
            "/api/auth/bootstrap-admin/",
            {"username": "first_admin", "password": "First-Admin-Strong-2026!"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        admin = User.objects.get(username="first_admin")
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_staff)
        self.assertEqual(admin.approval_status, User.ApprovalStatus.APPROVED)
        self.assertEqual(admin.reviewed_by, admin)
        self.assertEqual(
            permission_services.get_user_role_codes(admin),
            [permission_services.ROLE_SUPER_ADMIN],
        )
        self.assertEqual(
            self.client.get("/api/auth/setup-status/").data,
            {"registration_enabled": True, "requires_admin_setup": False},
        )

        duplicate = self.client.post(
            "/api/auth/bootstrap-admin/",
            {"username": "other_admin", "password": "Other-Admin-Strong-2026!"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(User.objects.count(), 1)

    def test_bootstrap_refuses_to_continue_when_migration_lock_is_missing(self):
        AccountBootstrapState.objects.all().delete()
        response = self.client.post(
            "/api/auth/bootstrap-admin/",
            {"username": "first_admin", "password": "First-Admin-Strong-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("请先执行数据库迁移", str(response.data))
        self.assertFalse(User.objects.exists())


class ManagedUserTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser(
            username="root",
            password="Root-Strong-Password-2026!",
        )
        self.client.force_authenticate(self.admin)

    def test_create_requires_password(self):
        response = self.client.post("/api/system/users/", {"username": "without_password"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_list_pagination_returns_distinct_second_page(self):
        for index in range(3):
            User.objects.create_user(username=f"pager_{index}")

        first = self.client.get("/api/system/users/", {"page": 1, "pageSize": 2})
        second = self.client.get("/api/system/users/", {"page": 2, "pageSize": 2})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["count"], 4)
        self.assertEqual(second.data["count"], 4)
        first_ids = {item["id"] for item in first.data["results"]}
        second_ids = {item["id"] for item in second.data["results"]}
        self.assertEqual(len(first_ids), 2)
        self.assertEqual(len(second_ids), 2)
        self.assertFalse(first_ids & second_ids)

    def test_create_search_update_and_reset_local_user(self):
        created = self.client.post(
            "/api/system/users/",
            {
                "username": "managed",
                "password": "Managed-Strong-2026!",
                "first_name": "本地",
                "last_name": "用户",
                "role_codes": [permission_services.ROLE_ADMIN],
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["approval_status"], User.ApprovalStatus.APPROVED)
        user_id = created.data["id"]
        listing = self.client.get("/api/system/users/", {"q": "本地"})
        self.assertEqual(listing.data["count"], 1)
        updated = self.client.patch(
            f"/api/system/users/{user_id}/",
            {"email": "managed@example.test"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        reset = self.client.post(
            f"/api/system/users/{user_id}/reset-password/",
            {"new_password": "Reset-Strong-2026!"},
            format="json",
        )
        self.assertEqual(reset.status_code, 200)
        user = User.objects.get(pk=user_id)
        self.assertTrue(user.check_password("Reset-Strong-2026!"))

    def test_plain_admin_cannot_modify_or_reset_superuser(self):
        # 普通管理员携带默认密码重置权限，也不能借此接管超级管理员账号。
        operator = User.objects.create_user(
            username="ops_admin",
            password="Ops-Strong-2026!",
        )
        permission_services.assign_roles_to_user(
            user=operator,
            role_codes=[permission_services.ROLE_ADMIN],
        )
        client = APIClient()
        client.force_authenticate(operator)

        reset = client.post(
            f"/api/system/users/{self.admin.pk}/reset-password/",
            {"new_password": "Hijack-Strong-2026!"},
            format="json",
        )
        self.assertEqual(reset.status_code, 400)
        self.assertFalse(
            User.objects.get(pk=self.admin.pk).check_password("Hijack-Strong-2026!")
        )

        patched = client.patch(
            f"/api/system/users/{self.admin.pk}/",
            {"username": "renamed_root"},
            format="json",
        )
        self.assertEqual(patched.status_code, 400)
        self.assertTrue(User.objects.filter(username="root").exists())

    def test_superuser_can_reset_other_superuser_password(self):
        other = User.objects.create_superuser(
            username="root_backup",
            password="Backup-Strong-2026!",
        )
        reset = self.client.post(
            f"/api/system/users/{other.pk}/reset-password/",
            {"new_password": "Backup-Reset-2026!"},
            format="json",
        )
        self.assertEqual(reset.status_code, 200)
        self.assertTrue(
            User.objects.get(pk=other.pk).check_password("Backup-Reset-2026!")
        )

    def test_admin_can_filter_approve_and_reapprove_registration(self):
        pending = services.register("pending_user", "Pending-Strong-2026!")
        listing = self.client.get(
            "/api/system/users/",
            {"approval_status": User.ApprovalStatus.PENDING},
        )
        self.assertEqual(listing.status_code, 200)
        self.assertEqual([item["username"] for item in listing.data["results"]], ["pending_user"])

        rejected = self.client.put(
            f"/api/system/users/{pending.pk}/approval/",
            {"approval_status": User.ApprovalStatus.REJECTED},
            format="json",
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.data["reviewed_by_username"], self.admin.username)

        approved = self.client.put(
            f"/api/system/users/{pending.pk}/approval/",
            {"approval_status": User.ApprovalStatus.APPROVED},
            format="json",
        )
        self.assertEqual(approved.status_code, 200)
        login = APIClient().post(
            "/api/auth/login/",
            {"username": "pending_user", "password": "Pending-Strong-2026!"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)

    def test_approved_user_cannot_be_rejected_and_superuser_cannot_be_reviewed(self):
        approved = User.objects.create_user(
            username="approved",
            password="Approved-Strong-2026!",
        )
        approved_response = self.client.put(
            f"/api/system/users/{approved.pk}/approval/",
            {"approval_status": User.ApprovalStatus.REJECTED},
            format="json",
        )
        self.assertEqual(approved_response.status_code, 400)
        superuser_response = self.client.put(
            f"/api/system/users/{self.admin.pk}/approval/",
            {"approval_status": User.ApprovalStatus.REJECTED},
            format="json",
        )
        self.assertEqual(superuser_response.status_code, 400)

    def test_member_without_approval_permission_is_denied(self):
        member = User.objects.create_user(
            username="member",
            password="Member-Strong-2026!",
        )
        pending = services.register("waiting", "Waiting-Strong-2026!")
        self.client.force_authenticate(member)
        response = self.client.put(
            f"/api/system/users/{pending.pk}/approval/",
            {"approval_status": User.ApprovalStatus.APPROVED},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_builtin_admin_role_can_approve_registration(self):
        permission_services.ensure_builtin_permissions(sync_defaults=True)
        administrator = User.objects.create_user(
            username="administrator",
            password="Administrator-Strong-2026!",
        )
        permission_services.assign_roles_to_user(
            user=administrator,
            role_codes=[permission_services.ROLE_ADMIN],
            operator=self.admin,
        )
        pending = services.register("admin_waiting", "Admin-Waiting-Strong-2026!")
        self.client.force_authenticate(administrator)

        response = self.client.put(
            f"/api/system/users/{pending.pk}/approval/",
            {"approval_status": User.ApprovalStatus.APPROVED},
            format="json",
        )

        self.assertEqual(response.status_code, 200)


class SuperAdminCommandsTests(TestCase):
    def test_bootstrap_and_set_super_admin_use_local_username(self):
        output = StringIO()
        call_command(
            "bootstrap_super_admin",
            username="first_admin",
            password="First-Admin-Strong-2026!",
            stdout=output,
        )
        first = User.objects.get(username="first_admin")
        self.assertTrue(first.is_superuser)
        self.assertTrue(UserRoleAssignment.objects.filter(account_user=first).exists())

        second = User.objects.create_user(username="second_admin", password="Second-Admin-Strong-2026!")
        call_command("set_super_admin", username=second.username, stdout=StringIO())
        second.refresh_from_db()
        self.assertTrue(second.is_superuser)
        self.assertEqual(permission_services.effective_role(second), permission_services.ROLE_SUPER_ADMIN)

    def test_bootstrap_rejects_second_initial_admin(self):
        User.objects.create_superuser(username="existing", password="Existing-Admin-Strong-2026!")
        with self.assertRaises(CommandError):
            call_command(
                "bootstrap_super_admin",
                username="another",
                password="Another-Admin-Strong-2026!",
            )

    def test_bootstrap_rejects_when_any_local_user_exists(self):
        User.objects.create_user(username="existing", password="Existing-User-Strong-2026!")
        with self.assertRaises(CommandError):
            call_command(
                "bootstrap_super_admin",
                username="first_admin",
                password="First-Admin-Strong-2026!",
            )
