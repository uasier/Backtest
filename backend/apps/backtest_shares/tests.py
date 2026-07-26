from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.dip_buy_backtest.views import (
    DipBuyBacktestShareCreateView,
    DrawdownBuyBacktestShareCreateView,
    PositionLossBacktestShareCreateView,
)
from apps.grid_backtest.views import GridBacktestShareCreateView
from apps.permissions import services as permission_services

from .models import BacktestShare


def sample_result(*, strategy_type: str = "grid") -> dict:
    """提供同时覆盖指标、权益曲线和成交的稳定快照。"""

    return {
        "symbol": "600519",
        "name": "贵州茅台",
        "start": "2025-07-21",
        "end": "2026-07-20",
        "strategy_type": strategy_type,
        "metrics": {
            "capital_return": 0.2,
            "capital_turnover_value": 50000,
            "total_return": 0.1,
        },
        "equity_curve": [
            {
                "time": 1_700_000_000,
                "strategy_value": 110000,
                "benchmark_value": 105000,
                "cash": 80000,
                "position": 300,
                "position_value": 30000,
                "position_pnl_ratio": 0.05,
            }
        ],
        "trades": [
            {
                "time": 1_700_000_000,
                "side": "buy",
                "quantity": 300,
                "execution_price": 100,
            }
        ],
        "warnings": [],
    }


class BacktestShareApiTests(TestCase):
    def setUp(self):
        permission_services.ensure_builtin_permissions(sync_defaults=True)
        self.user = User.objects.create_user(
            username="share_member",
            password="Share-Member-2026!",
        )
        permission_services.assign_roles_to_user(user=self.user, role_codes=["member"])
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def grid_payload(self) -> dict:
        return {
            "symbol": "600519",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "interval": "1d",
            "lower_price": "8",
            "upper_price": "12",
            "grid_mode": "price",
            "price_step": "1",
            "trade_mode": "quantity",
            "quantity_per_trade": 100,
            "initial_cash": "100000",
        }

    def dip_payload(self) -> dict:
        return {
            "symbol": "600519",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "drop_threshold": "0.03",
            "take_profit_threshold": "0.05",
            "quantity_per_add": 100,
            "initial_cash": "100000",
        }

    def position_loss_payload(self) -> dict:
        return {
            "symbol": "600519",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "position_loss_threshold": "0.02",
            "take_profit_threshold": "0.05",
            "quantity_per_add": 100,
            "initial_cash": "100000",
        }

    def drawdown_payload(self) -> dict:
        return {
            "symbol": "600519",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "drawdown_threshold": "0.02",
            "take_profit_threshold": "0.05",
            "quantity_per_add": 100,
            "initial_cash": "100000",
        }

    def test_four_pages_use_independent_create_endpoints_and_server_results(self):
        cases = [
            (
                "/api/grid-backtests/shares/",
                self.grid_payload(),
                GridBacktestShareCreateView,
                BacktestShare.StrategyType.GRID,
            ),
            (
                "/api/dip-buy-backtests/shares/",
                self.dip_payload(),
                DipBuyBacktestShareCreateView,
                BacktestShare.StrategyType.DAILY_DROP,
            ),
            (
                "/api/position-loss-backtests/shares/",
                self.position_loss_payload(),
                PositionLossBacktestShareCreateView,
                BacktestShare.StrategyType.POSITION_LOSS,
            ),
            (
                "/api/drawdown-buy-backtests/shares/",
                self.drawdown_payload(),
                DrawdownBuyBacktestShareCreateView,
                BacktestShare.StrategyType.DRAWDOWN,
            ),
        ]

        for path, payload, view_class, strategy_type in cases:
            authoritative_result = sample_result(strategy_type=strategy_type)
            with (
                self.subTest(path=path),
                patch.object(
                    view_class,
                    "execute_service",
                    return_value=authoritative_result,
                ) as execute,
            ):
                response = self.client.post(
                    path,
                    {**payload, "result": {"metrics": {"total_return": 999}}},
                    format="json",
                )

                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.data["schema_version"], 2)
                self.assertEqual(response.data["strategy"], strategy_type)
                share = BacktestShare.objects.get(token=response.data["token"])
                self.assertEqual(share.creator, self.user)
                self.assertEqual(share.strategy_type, strategy_type)
                self.assertEqual(share.result_snapshot, authoritative_result)
                self.assertNotIn("result", share.parameter_snapshot)
                execute.assert_called_once()

        self.assertEqual(BacktestShare.objects.count(), 4)
        grid, dip, position, drawdown = BacktestShare.objects.order_by("created_at")
        self.assertEqual(grid.parameter_snapshot["lower_price"], 8.0)
        self.assertNotIn("position_loss_threshold", dip.parameter_snapshot)
        self.assertNotIn("drop_threshold", position.parameter_snapshot)
        self.assertEqual(drawdown.parameter_snapshot["drawdown_threshold"], 0.02)
        self.assertNotIn("position_loss_threshold", drawdown.parameter_snapshot)

    def test_create_requires_authentication_and_valid_parameters(self):
        anonymous = APIClient()
        self.assertEqual(
            anonymous.post(
                "/api/grid-backtests/shares/",
                self.grid_payload(),
                format="json",
            ).status_code,
            401,
        )

        invalid = self.client.post(
            "/api/grid-backtests/shares/",
            {**self.grid_payload(), "quantity_per_trade": 150},
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("quantity_per_trade", invalid.data)
        self.assertEqual(BacktestShare.objects.count(), 0)

    def test_amount_sizing_share_only_saves_amount_field(self):
        payload = self.dip_payload()
        payload.pop("quantity_per_add")
        payload["amount_per_add"] = "20000"
        with patch.object(
            DipBuyBacktestShareCreateView,
            "execute_service",
            return_value=sample_result(strategy_type="daily_drop"),
        ):
            response = self.client.post(
                "/api/dip-buy-backtests/shares/",
                payload,
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        share = BacktestShare.objects.get(token=response.data["token"])
        self.assertEqual(share.parameter_snapshot["amount_per_add"], 20_000)
        self.assertNotIn("quantity_per_add", share.parameter_snapshot)

    def test_public_detail_is_anonymous_read_only_and_excludes_creator(self):
        share = BacktestShare.objects.create(
            creator=self.user,
            strategy_type=BacktestShare.StrategyType.GRID,
            parameter_snapshot=self.grid_payload(),
            result_snapshot=sample_result(),
        )
        public = APIClient()
        public.credentials(HTTP_AUTHORIZATION="Bearer expired-or-invalid")

        response = public.get(f"/api/public/backtest-shares/{share.token}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["token"], str(share.token))
        self.assertEqual(response.data["strategy"], "grid")
        self.assertEqual(response.data["parameters"]["price_step"], "1")
        self.assertEqual(response.data["result"]["metrics"]["total_return"], 0.1)
        self.assertEqual(len(response.data["result"]["equity_curve"]), 1)
        self.assertEqual(len(response.data["result"]["trades"]), 1)
        self.assertNotIn("creator", response.data)
        self.assertNotIn("username", str(response.data))

    def test_public_snapshot_survives_creator_deletion_and_unknown_token_is_404(self):
        share = BacktestShare.objects.create(
            creator=self.user,
            strategy_type=BacktestShare.StrategyType.DAILY_DROP,
            parameter_snapshot=self.dip_payload(),
            result_snapshot=sample_result(strategy_type="daily_drop"),
        )
        token = share.token
        self.user.delete()

        response = APIClient().get(f"/api/public/backtest-shares/{token}/")

        self.assertEqual(response.status_code, 200)
        share.refresh_from_db()
        self.assertIsNone(share.creator)
        self.assertEqual(
            APIClient().get("/api/public/backtest-shares/00000000-0000-4000-8000-000000000000/").status_code,
            404,
        )

    def test_all_model_fields_have_chinese_metadata(self):
        for field_name in (
            "token",
            "creator",
            "strategy_type",
            "parameter_snapshot",
            "result_snapshot",
            "schema_version",
            "created_at",
        ):
            with self.subTest(field=field_name):
                verbose_name = str(BacktestShare._meta.get_field(field_name).verbose_name)
                self.assertTrue(verbose_name)
                self.assertRegex(verbose_name, r"[\u4e00-\u9fff]")
