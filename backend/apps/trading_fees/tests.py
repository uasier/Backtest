from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.permissions import services as permission_services
from apps.permissions.models import PermissionRole

from .models import TradingFeeConfig


class TradingFeeConfigApiTests(TestCase):
    def setUp(self):
        permission_services.ensure_builtin_permissions(sync_defaults=True)
        self.user = User.objects.create_user(username="fee_member", password="Fee-Member-2026!")
        self.other_user = User.objects.create_user(username="fee_other", password="Fee-Other-2026!")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def payload(self, **overrides) -> dict:
        values = {
            "commission_rate": "0.000180",
            "min_commission": "2.50",
            "stamp_duty_rate": "0.000500",
            "slippage_rate": "0.000200",
        }
        values.update(overrides)
        return values

    def test_get_returns_system_defaults_without_creating_row(self):
        response = self.client.get("/api/trading-fees/me/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["commission_rate"], 0.0003)
        self.assertEqual(response.data["min_commission"], 5.0)
        self.assertFalse(response.data["is_customized"])
        self.assertIsNone(response.data["updated_at"])
        self.assertFalse(TradingFeeConfig.objects.exists())

    def test_put_creates_and_get_returns_current_user_config(self):
        saved = self.client.put("/api/trading-fees/me/", self.payload(), format="json")
        loaded = self.client.get("/api/trading-fees/me/")

        self.assertEqual(saved.status_code, 200)
        self.assertTrue(saved.data["is_customized"])
        self.assertIsNotNone(saved.data["updated_at"])
        self.assertEqual(loaded.data["commission_rate"], 0.00018)
        self.assertEqual(loaded.data["min_commission"], 2.5)
        config = TradingFeeConfig.objects.get(user=self.user)
        self.assertEqual(config.slippage_rate, Decimal("0.000200"))

    def test_put_updates_existing_row_instead_of_duplicating(self):
        self.client.put("/api/trading-fees/me/", self.payload(), format="json")
        self.client.put(
            "/api/trading-fees/me/",
            self.payload(min_commission="8.00"),
            format="json",
        )

        self.assertEqual(TradingFeeConfig.objects.filter(user=self.user).count(), 1)
        self.assertEqual(TradingFeeConfig.objects.get(user=self.user).min_commission, Decimal("8.00"))

    def test_current_user_cannot_read_or_overwrite_other_user_config(self):
        other = TradingFeeConfig.objects.create(
            user=self.other_user,
            commission_rate=Decimal("0.001000"),
            min_commission=Decimal("10.00"),
            stamp_duty_rate=Decimal("0.001000"),
            slippage_rate=Decimal("0.001000"),
        )

        loaded = self.client.get("/api/trading-fees/me/")
        self.client.put("/api/trading-fees/me/", self.payload(), format="json")

        self.assertFalse(loaded.data["is_customized"])
        other.refresh_from_db()
        self.assertEqual(other.commission_rate, Decimal("0.001000"))
        self.assertEqual(TradingFeeConfig.objects.filter(user=self.user).count(), 1)

    def test_invalid_rates_are_rejected(self):
        response = self.client.put(
            "/api/trading-fees/me/",
            self.payload(commission_rate="0.020001", slippage_rate="-0.000001"),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("commission_rate", response.data)
        self.assertIn("slippage_rate", response.data)
        self.assertFalse(TradingFeeConfig.objects.exists())

    def test_permission_map_separates_view_and_update(self):
        restricted = PermissionRole.objects.create(code="fee_restricted", name="交易费用受限角色")
        permission_services.assign_roles_to_user(user=self.user, role_codes=[restricted.code])

        get_response = self.client.get("/api/trading-fees/me/")
        put_response = self.client.put("/api/trading-fees/me/", self.payload(), format="json")

        self.assertEqual(get_response.status_code, 403)
        self.assertEqual(put_response.status_code, 403)
