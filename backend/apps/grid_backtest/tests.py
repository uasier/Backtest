from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.market_data.models import MarketDataExtraction
from apps.market_data.services import MarketDataNotReadyError
from apps.market_data.storage import DatasetError, TooManyBarsError
from apps.permissions import services as permission_services
from apps.permissions.models import PermissionRole
from apps.trading_fees.models import TradingFeeConfig

from .engine import GridBacktestConfig, GridBacktestError, run_grid_backtest


def backtest_config(**overrides) -> GridBacktestConfig:
    values = {
        "lower_price": Decimal("8"),
        "upper_price": Decimal("12"),
        "grid_count": 4,
        "quantity_per_grid": 100,
        "initial_cash": Decimal("10000"),
        "commission_rate": Decimal("0"),
        "min_commission": Decimal("0"),
        "stamp_duty_rate": Decimal("0"),
        "slippage_rate": Decimal("0"),
    }
    values.update(overrides)
    return GridBacktestConfig(**values)


def bar(timestamp: int, *, open_price: float, high: float, low: float, close: float) -> dict:
    return {
        "time": timestamp,
        "open": open_price,
        "high": high,
        "low": low,
        "close": close,
        "volume": 10_000,
    }


class GridBacktestEngineTests(SimpleTestCase):
    def test_upward_crossing_sells_one_grid_and_records_equity(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
                bar(2_000, open_price=10.5, high=11.2, low=10.5, close=11.2),
            ],
            backtest_config(),
        )

        self.assertEqual(result["grid_levels"], [8.0, 9.0, 10.0, 11.0, 12.0])
        self.assertEqual(result["metrics"]["initial_position"], 200)
        self.assertEqual(result["metrics"]["grid_trade_count"], 1)
        self.assertEqual(result["metrics"]["sell_count"], 1)
        self.assertEqual(result["metrics"]["ending_position"], 100)
        self.assertAlmostEqual(result["metrics"]["final_value"], 10_120)
        self.assertEqual(result["metrics"]["capital_turnover_value"], 2100)
        self.assertAlmostEqual(
            result["metrics"]["capital_return"],
            120 / 2100,
        )
        self.assertEqual(len(result["equity_curve"]), 2)
        self.assertEqual(
            [
                {
                    "position": point["position"],
                    "position_value": point["position_value"],
                    "cash": point["cash"],
                    "strategy_value": point["strategy_value"],
                }
                for point in result["equity_curve"]
            ],
            [
                {
                    "position": 200,
                    "position_value": 2_100.0,
                    "cash": 7_900.0,
                    "strategy_value": 10_000.0,
                },
                {
                    "position": 100,
                    "position_value": 1_120.0,
                    "cash": 9_000.0,
                    "strategy_value": 10_120.0,
                },
            ],
        )
        self.assertAlmostEqual(
            result["equity_curve"][1]["benchmark_value"],
            10_666.666667,
            places=6,
        )
        self.assertEqual(result["equity_curve"][0]["position_pnl_ratio"], 0)
        self.assertAlmostEqual(
            result["equity_curve"][1]["position_pnl_ratio"],
            11.2 / 10.5 - 1,
            places=6,
        )
        self.assertEqual(result["trades"][1]["grid_level"], 11.0)

    def test_capital_turnover_counts_each_intrabar_purchase(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
                bar(2_000, open_price=10.5, high=11.2, low=8.5, close=11.2),
            ],
            backtest_config(),
        )

        self.assertEqual(result["metrics"]["capital_turnover_value"], 4000)
        self.assertAlmostEqual(
            result["metrics"]["capital_return"],
            120 / 4000,
        )

    def test_downward_crossing_buys_one_grid(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
                bar(2_000, open_price=10.5, high=10.5, low=9.5, close=9.5),
            ],
            backtest_config(),
        )

        self.assertEqual(result["metrics"]["grid_trade_count"], 1)
        self.assertEqual(result["metrics"]["buy_count"], 2)
        self.assertEqual(result["metrics"]["ending_position"], 300)
        self.assertEqual(result["trades"][1]["grid_level"], 10.0)
        self.assertAlmostEqual(result["metrics"]["max_drawdown"], 0.025)

    def test_bullish_bar_visits_low_before_high(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
                bar(2_000, open_price=10.5, high=11.5, low=9.5, close=11),
            ],
            backtest_config(),
        )

        self.assertEqual(
            [trade["side"] for trade in result["trades"]],
            ["buy", "buy", "sell", "sell", "buy"],
        )
        self.assertEqual(
            [trade["grid_level"] for trade in result["trades"][1:]],
            [10.0, 10.0, 11.0, 11.0],
        )

    def test_fees_slippage_and_fifo_realized_profit_are_applied(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
                bar(2_000, open_price=10.5, high=11.2, low=10.5, close=11.2),
            ],
            backtest_config(
                commission_rate=Decimal("0.001"),
                min_commission=Decimal("5"),
                stamp_duty_rate=Decimal("0.0005"),
                slippage_rate=Decimal("0.001"),
            ),
        )

        self.assertGreater(result["metrics"]["total_fees"], 10)
        self.assertLess(result["trades"][1]["execution_price"], 11)
        self.assertGreater(result["metrics"]["realized_pnl"], 0)
        self.assertLess(result["equity_curve"][0]["position_pnl_ratio"], 0)

    def test_position_pnl_ratio_is_zero_after_selling_all_inventory(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
                bar(2_000, open_price=10.5, high=12, low=10.5, close=12),
            ],
            backtest_config(),
        )

        self.assertEqual(result["metrics"]["ending_position"], 0)
        self.assertEqual(result["equity_curve"][-1]["position_pnl_ratio"], 0)

    def test_cash_shortage_skips_later_grid_buy(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
                bar(2_000, open_price=10.5, high=10.5, low=8.5, close=8.5),
            ],
            backtest_config(initial_cash=Decimal("2500")),
        )

        self.assertEqual(result["metrics"]["skipped_order_count"], 1)
        self.assertEqual(result["metrics"]["grid_trade_count"], 0)

    def test_invalid_range_cash_and_bar_data_fail_clearly(self):
        bars = [
            bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
            bar(2_000, open_price=10.5, high=11, low=10, close=10.8),
        ]
        with self.assertRaisesRegex(GridBacktestError, "严格位于"):
            run_grid_backtest(bars, backtest_config(lower_price=Decimal("11")))
        with self.assertRaisesRegex(GridBacktestError, "初始资金不足"):
            run_grid_backtest(bars, backtest_config(initial_cash=Decimal("100")))
        with self.assertRaisesRegex(GridBacktestError, "最高价"):
            run_grid_backtest(
                [bars[0], bar(2_000, open_price=10.5, high=9, low=8, close=10)],
                backtest_config(),
            )

    def test_trade_details_are_capped_without_losing_statistics(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
                bar(2_000, open_price=10.5, high=11.2, low=10.5, close=11.2),
            ],
            backtest_config(),
            max_trade_details=1,
        )

        self.assertTrue(result["trades_truncated"])
        self.assertEqual(len(result["trades"]), 1)
        self.assertEqual(result["metrics"]["transaction_count"], 2)


class GridBacktestApiTests(TestCase):
    def setUp(self):
        permission_services.ensure_builtin_permissions(sync_defaults=True)
        self.user = User.objects.create_user(username="backtest_member", password="Backtest-2026!")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.job = MarketDataExtraction.objects.create(
            symbol="600519",
            exchange="SH",
            instrument_name="贵州茅台",
            status=MarketDataExtraction.Status.SUCCEEDED,
            requested_start=date(2021, 7, 20),
            requested_end=date(2026, 7, 20),
            actual_start=date(2021, 7, 20),
            actual_end=date(2026, 7, 20),
            dataset_path="600519.SH/snapshot",
        )
        self.metadata = {
            "instrument": {"exchange": "SH", "name": "贵州茅台"},
            "coverage": {
                "actual_start_date": "2021-07-20",
                "actual_end_date": "2026-07-20",
                "adjustment": "未复权",
            },
            "ohlc": {"method": "minute_close_path_reconstruction"},
        }
        self.bars = [
            bar(1_657_000_000, open_price=10.5, high=10.5, low=10.5, close=10.5),
            bar(1_657_086_400, open_price=10.5, high=11.2, low=10.5, close=11.2),
        ]

    def request_payload(self, **overrides) -> dict:
        payload = {
            "symbol": "600519",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "interval": "1d",
            "lower_price": "8",
            "upper_price": "12",
            "grid_count": 4,
            "quantity_per_grid": 100,
            "initial_cash": "10000",
        }
        payload.update(overrides)
        return payload

    @patch("apps.grid_backtest.services.query_snapshot_bars")
    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_coverage_uses_page_specific_endpoint_and_existing_snapshot(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = [self.bars[-1]]

        response = self.client.get("/api/grid-backtests/coverage/600519/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["latest_close"], 11.2)
        self.assertEqual(response.data["suggested_start"], "2021-07-20")
        self.assertEqual(response.data["suggested_end"], "2026-07-20")
        self.assertEqual(response.data["defaults"]["quantity_per_grid"], 100)
        self.assertEqual(response.data["trading_fee_source"], "system")
        self.assertEqual(response.data["kline"]["interval"], "1d")
        self.assertEqual(response.data["kline"]["bars"], [self.bars[-1]])
        query.assert_called_once()
        self.assertEqual(query.call_args.kwargs["start"], date(2021, 7, 20))
        self.assertEqual(query.call_args.kwargs["end"], date(2026, 7, 20))

    @patch("apps.grid_backtest.services.query_snapshot_bars")
    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_coverage_clamps_five_year_window_to_available_start(self, coverage, query):
        self.job.actual_start = date(2024, 1, 2)
        coverage.return_value = (self.job, self.metadata)
        query.return_value = [self.bars[-1]]

        response = self.client.get("/api/grid-backtests/coverage/600519/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["suggested_start"], "2024-01-02")
        self.assertEqual(query.call_args.kwargs["start"], date(2024, 1, 2))

    @patch("apps.market_data.services.latest_complete_market_date", return_value=date(2026, 7, 20))
    def test_market_data_prepare_and_status_use_grid_specific_endpoints(self, _latest_date):
        self.job.metadata = self.metadata
        self.job.save(update_fields=["metadata"])

        prepared = self.client.post(
            "/api/grid-backtests/market-data/prepare/",
            {"symbol": "600519"},
            format="json",
        )
        status_response = self.client.get("/api/grid-backtests/market-data/status/600519/")

        self.assertEqual(prepared.status_code, 200)
        self.assertEqual(prepared.data["id"], self.job.pk)
        self.assertIn("已是最新", prepared.data["message"])
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(
            status_response.data["available_coverage"]["actual_end_date"],
            "2026-07-20",
        )

    def test_market_data_prepare_starts_incremental_update_for_existing_snapshot(self):
        with (
            patch(
                "apps.market_data.services.latest_complete_market_date",
                return_value=date(2026, 7, 22),
            ),
            patch("apps.market_data.services.schedule_extraction") as schedule,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                "/api/grid-backtests/market-data/prepare/",
                {"symbol": "600519"},
                format="json",
            )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["status"], MarketDataExtraction.Status.QUEUED)
        self.assertIn("增量更新", response.data["message"])
        schedule.assert_called_once_with(response.data["id"])

    def test_market_data_prepare_starts_full_load_when_snapshot_is_missing(self):
        MarketDataExtraction.objects.all().delete()
        with (
            patch(
                "apps.market_data.services.latest_complete_market_date",
                return_value=date(2026, 7, 22),
            ),
            patch("apps.market_data.services.schedule_extraction") as schedule,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                "/api/grid-backtests/market-data/prepare/",
                {"symbol": "000001"},
                format="json",
            )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["status"], MarketDataExtraction.Status.QUEUED)
        self.assertIn("首次提取", response.data["message"])
        schedule.assert_called_once_with(response.data["id"])

    @patch("apps.grid_backtest.services.query_snapshot_bars")
    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_coverage_automatically_uses_current_user_trading_fees(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = [self.bars[-1]]
        TradingFeeConfig.objects.create(
            user=self.user,
            commission_rate=Decimal("0.000180"),
            min_commission=Decimal("2.50"),
            stamp_duty_rate=Decimal("0.000400"),
            slippage_rate=Decimal("0.000200"),
        )

        response = self.client.get("/api/grid-backtests/coverage/600519/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["trading_fee_source"], "user")
        self.assertEqual(response.data["defaults"]["commission_rate"], 0.00018)
        self.assertEqual(response.data["defaults"]["min_commission"], 2.5)
        self.assertEqual(response.data["defaults"]["stamp_duty_rate"], 0.0004)
        self.assertEqual(response.data["defaults"]["slippage_rate"], 0.0002)

    @patch("apps.grid_backtest.services.query_snapshot_bars")
    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_run_returns_metrics_curve_trades_and_assumptions(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.post(
            "/api/grid-backtests/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["interval"], "1d")
        self.assertEqual(response.data["bar_count"], 2)
        self.assertEqual(response.data["metrics"]["grid_trade_count"], 1)
        self.assertIn("capital_turnover_value", response.data["metrics"])
        self.assertIn("capital_return", response.data["metrics"])
        self.assertNotIn("capital_utilization", response.data["metrics"])
        self.assertNotIn("utilized_capital_return", response.data["metrics"])
        self.assertEqual(response.data["trading_fee_source"], "system")
        self.assertEqual(response.data["trading_fees"]["commission_rate"], 0.0003)
        self.assertEqual(len(response.data["equity_curve"]), 2)
        self.assertIn("position_pnl_ratio", response.data["equity_curve"][0])
        self.assertEqual(len(response.data["trades"]), 2)
        self.assertIn("开→低→高→收", response.data["execution_assumption"])
        self.assertTrue(any("未复权" in item for item in response.data["warnings"]))

    @patch("apps.grid_backtest.services.query_snapshot_bars")
    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_run_uses_current_user_fees_and_ignores_client_fee_values(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars
        TradingFeeConfig.objects.create(
            user=self.user,
            commission_rate=Decimal("0.000180"),
            min_commission=Decimal("2.50"),
            stamp_duty_rate=Decimal("0.000400"),
            slippage_rate=Decimal("0.000200"),
        )

        response = self.client.post(
            "/api/grid-backtests/run/",
            self.request_payload(
                commission_rate="0.019999",
                min_commission="99.00",
                stamp_duty_rate="0.019999",
                slippage_rate="0.099999",
            ),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["trading_fee_source"], "user")
        self.assertEqual(
            response.data["trading_fees"],
            {
                "commission_rate": 0.00018,
                "min_commission": 2.5,
                "stamp_duty_rate": 0.0004,
                "slippage_rate": 0.0002,
            },
        )
        self.assertEqual(response.data["trades"][0]["commission"], 2.5)

    def test_invalid_quantity_is_rejected_before_engine_runs(self):
        response = self.client.post(
            "/api/grid-backtests/run/",
            self.request_payload(quantity_per_grid=150),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("quantity_per_grid", response.data)

    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_missing_existing_data_returns_404(self, coverage):
        coverage.side_effect = MarketDataNotReadyError("尚无可查询数据")

        response = self.client.get("/api/grid-backtests/coverage/000001/")

        self.assertEqual(response.status_code, 404)
        self.assertIn("尚无可查询数据", response.data["detail"])

    @patch("apps.grid_backtest.services.query_snapshot_bars")
    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_over_limit_query_returns_suggested_interval(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.side_effect = TooManyBarsError(2001, 2000)

        response = self.client.post(
            "/api/grid-backtests/run/",
            self.request_payload(interval="1m"),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["count"], 2001)
        self.assertEqual(response.data["suggested_interval"], "1d")

    @patch("apps.grid_backtest.services.query_snapshot_bars")
    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_broken_existing_snapshot_returns_404(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.side_effect = DatasetError("日线文件不存在")

        response = self.client.post(
            "/api/grid-backtests/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertIn("日线文件不存在", response.data["detail"])

    def test_user_without_grid_permission_is_denied(self):
        restricted = PermissionRole.objects.create(code="grid_restricted", name="回测受限角色")
        permission_services.assign_roles_to_user(user=self.user, role_codes=[restricted.code])

        coverage = self.client.get("/api/grid-backtests/coverage/600519/")
        prepare = self.client.post(
            "/api/grid-backtests/market-data/prepare/",
            {"symbol": "600519"},
            format="json",
        )
        status_response = self.client.get("/api/grid-backtests/market-data/status/600519/")
        run = self.client.post("/api/grid-backtests/run/", self.request_payload(), format="json")

        self.assertEqual(coverage.status_code, 403)
        self.assertEqual(prepare.status_code, 403)
        self.assertEqual(status_response.status_code, 403)
        self.assertEqual(run.status_code, 403)
