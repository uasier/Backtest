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

from .engine import DipBuyBacktestConfig, DipBuyBacktestError, run_dip_buy_backtest
from .serializers import DrawdownBuyBacktestRequestSerializer


def strategy_config(**overrides) -> DipBuyBacktestConfig:
    values = {
        "strategy_type": "daily_drop",
        "drop_threshold": Decimal("0.05"),
        "drawdown_threshold": Decimal("0.02"),
        "position_loss_threshold": Decimal("0.02"),
        "take_profit_threshold": Decimal("0.05"),
        "quantity_per_add": 100,
        "initial_cash": Decimal("10000"),
        "commission_rate": Decimal("0"),
        "min_commission": Decimal("0"),
        "stamp_duty_rate": Decimal("0"),
        "slippage_rate": Decimal("0"),
    }
    values.update(overrides)
    return DipBuyBacktestConfig(**values)


def bar(day: int, *, open_price: float, high: float, low: float, close: float) -> dict:
    return {
        "time": 1_700_000_000 + day * 86_400,
        "open": open_price,
        "high": high,
        "low": low,
        "close": close,
        "volume": 10_000,
    }


def completed_cycle_bars() -> list[dict]:
    return [
        bar(0, open_price=100, high=100, low=100, close=100),
        bar(1, open_price=100, high=100, low=90, close=90),
        bar(2, open_price=91, high=100, low=90, close=100),
        bar(3, open_price=101, high=101, low=101, close=101),
    ]


class DipBuyBacktestEngineTests(SimpleTestCase):
    def test_drawdown_request_fields_all_have_chinese_help_text(self):
        serializer = DrawdownBuyBacktestRequestSerializer()

        self.assertTrue(serializer.fields)
        for field_name, field in serializer.fields.items():
            with self.subTest(field=field_name):
                self.assertRegex(str(field.help_text), r"[\u4e00-\u9fff]")

    def test_drop_signal_buys_next_open_and_profit_signal_liquidates_next_open(self):
        result = run_dip_buy_backtest(completed_cycle_bars(), strategy_config())

        self.assertEqual([trade["side"] for trade in result["trades"]], ["buy", "sell"])
        self.assertEqual(result["trades"][0]["signal_time"], completed_cycle_bars()[1]["time"])
        self.assertEqual(result["trades"][0]["time"], completed_cycle_bars()[2]["time"])
        self.assertEqual(result["trades"][0]["execution_price"], 91.0)
        self.assertEqual(result["trades"][1]["execution_price"], 101.0)
        self.assertEqual(result["metrics"]["executed_add_count"], 1)
        self.assertEqual(result["metrics"]["liquidation_count"], 1)
        self.assertEqual(result["metrics"]["ending_position"], 0)
        self.assertEqual(result["metrics"]["final_value"], 11_000)
        self.assertEqual(result["metrics"]["capital_turnover_value"], 4550)
        self.assertAlmostEqual(
            result["metrics"]["capital_return"],
            1000 / 4550,
        )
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
                    "position": 0,
                    "position_value": 0.0,
                    "cash": 10_000.0,
                    "strategy_value": 10_000.0,
                },
                {
                    "position": 0,
                    "position_value": 0.0,
                    "cash": 10_000.0,
                    "strategy_value": 10_000.0,
                },
                {
                    "position": 100,
                    "position_value": 10_000.0,
                    "cash": 900.0,
                    "strategy_value": 10_900.0,
                },
                {
                    "position": 0,
                    "position_value": 0.0,
                    "cash": 11_000.0,
                    "strategy_value": 11_000.0,
                },
            ],
        )
        self.assertTrue(
            all(
                point["position_pnl_ratio"] == point["net_floating_return"]
                for point in result["equity_curve"]
            )
        )

    def test_amount_mode_converts_budget_to_round_lot_at_execution_price(self):
        result = run_dip_buy_backtest(
            completed_cycle_bars(),
            strategy_config(
                quantity_per_add=None,
                amount_per_add=Decimal("20000"),
                initial_cash=Decimal("50000"),
            ),
        )

        self.assertEqual(result["add_sizing_mode"], "amount")
        self.assertIsNone(result["quantity_per_add"])
        self.assertEqual(result["amount_per_add"], 20_000)
        self.assertEqual(result["trades"][0]["quantity"], 200)
        self.assertEqual(result["trades"][0]["notional"], 18_200)
        self.assertLessEqual(result["trades"][0]["notional"], 20_000)

    def test_add_sizing_requires_exactly_one_quantity_or_amount(self):
        with self.assertRaisesRegex(DipBuyBacktestError, "必须且只能"):
            run_dip_buy_backtest(
                completed_cycle_bars(),
                strategy_config(amount_per_add=Decimal("10000")),
            )
        with self.assertRaisesRegex(DipBuyBacktestError, "必须且只能"):
            run_dip_buy_backtest(
                completed_cycle_bars(),
                strategy_config(quantity_per_add=None),
            )

    def test_position_loss_initial_amount_must_buy_at_least_one_lot(self):
        with self.assertRaisesRegex(DipBuyBacktestError, "不足以.*100"):
            run_dip_buy_backtest(
                completed_cycle_bars(),
                strategy_config(
                    strategy_type="position_loss",
                    quantity_per_add=None,
                    amount_per_add=Decimal("9999"),
                ),
            )

    def test_liquidation_can_be_followed_by_a_new_cycle(self):
        bars = completed_cycle_bars() + [
            bar(4, open_price=101, high=101, low=90, close=90),
            bar(5, open_price=90, high=100, low=90, close=100),
            bar(6, open_price=100, high=100, low=100, close=100),
        ]

        result = run_dip_buy_backtest(bars, strategy_config())

        self.assertEqual(result["metrics"]["completed_cycle_count"], 2)
        self.assertEqual(result["metrics"]["executed_add_count"], 2)
        self.assertEqual(result["metrics"]["ending_position"], 0)
        self.assertEqual([trade["side"] for trade in result["trades"]], ["buy", "sell", "buy", "sell"])

    def test_insufficient_cash_skips_add_without_negative_balance(self):
        result = run_dip_buy_backtest(
            completed_cycle_bars()[:3],
            strategy_config(initial_cash=Decimal("1000")),
        )

        self.assertEqual(result["metrics"]["skipped_add_count"], 1)
        self.assertEqual(result["metrics"]["executed_add_count"], 0)
        self.assertEqual(result["metrics"]["ending_cash"], 1000)
        self.assertEqual(result["trades"], [])

    def test_last_day_signal_is_not_backfilled(self):
        bars = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=100, close=100),
            bar(2, open_price=100, high=100, low=90, close=90),
        ]

        result = run_dip_buy_backtest(bars, strategy_config())

        self.assertEqual(result["pending_signal"], "add")
        self.assertEqual(result["metrics"]["unexecuted_signal_count"], 1)
        self.assertEqual(result["metrics"]["transaction_count"], 0)
        self.assertEqual(result["metrics"]["capital_turnover_value"], 0)
        # 全程没有成交，不存在资金收益率。
        self.assertIsNone(result["metrics"]["capital_return"])

    def test_exit_cost_and_slippage_are_included_in_profit_signal(self):
        bars = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=90, close=90),
            bar(2, open_price=91, high=96, low=90, close=96),
            bar(3, open_price=96, high=96, low=96, close=96),
        ]
        without_slippage = run_dip_buy_backtest(bars, strategy_config())
        with_slippage = run_dip_buy_backtest(
            bars,
            strategy_config(slippage_rate=Decimal("0.01")),
        )

        self.assertEqual(without_slippage["metrics"]["take_profit_signal_count"], 1)
        self.assertEqual(without_slippage["metrics"]["liquidation_count"], 1)
        self.assertEqual(with_slippage["metrics"]["take_profit_signal_count"], 0)
        self.assertEqual(with_slippage["metrics"]["ending_position"], 100)

    def test_commission_and_stamp_duty_reduce_realized_profit(self):
        result = run_dip_buy_backtest(
            completed_cycle_bars(),
            strategy_config(
                commission_rate=Decimal("0.001"),
                min_commission=Decimal("5"),
                stamp_duty_rate=Decimal("0.0005"),
            ),
        )

        self.assertGreater(result["metrics"]["total_fees"], 10)
        self.assertLess(result["metrics"]["realized_pnl"], 1000)
        self.assertEqual(result["metrics"]["ending_position"], 0)

    def test_invalid_parameters_and_bar_data_fail_clearly(self):
        with self.assertRaisesRegex(DipBuyBacktestError, "日跌幅"):
            run_dip_buy_backtest(completed_cycle_bars(), strategy_config(drop_threshold=Decimal("0")))
        with self.assertRaisesRegex(DipBuyBacktestError, "100"):
            run_dip_buy_backtest(completed_cycle_bars(), strategy_config(quantity_per_add=150))
        with self.assertRaisesRegex(DipBuyBacktestError, "最高价"):
            run_dip_buy_backtest(
                [
                    completed_cycle_bars()[0],
                    bar(1, open_price=100, high=80, low=70, close=90),
                    completed_cycle_bars()[2],
                ],
                strategy_config(),
            )

    def test_trade_details_are_capped_without_losing_statistics(self):
        result = run_dip_buy_backtest(
            completed_cycle_bars(),
            strategy_config(),
            max_trade_details=1,
        )

        self.assertTrue(result["trades_truncated"])
        self.assertEqual(len(result["trades"]), 1)
        self.assertEqual(result["metrics"]["transaction_count"], 2)

    def test_position_loss_strategy_builds_position_and_adds_at_each_loss_level(self):
        bars = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=97, high=98, low=97, close=97),
            bar(3, open_price=97, high=97, low=94.5, close=94.5),
            bar(4, open_price=94, high=94, low=94, close=94),
        ]

        result = run_dip_buy_backtest(
            bars,
            strategy_config(
                strategy_type="position_loss",
                initial_cash=Decimal("50000"),
                take_profit_threshold=Decimal("2"),
            ),
        )

        self.assertEqual(result["strategy_type"], "position_loss")
        self.assertEqual(result["position_loss_threshold"], 0.02)
        self.assertEqual(
            [trade["reason"] for trade in result["trades"]],
            ["initial_position", "position_loss_add", "position_loss_add"],
        )
        self.assertEqual(result["trades"][0]["time"], bars[0]["time"])
        self.assertEqual(result["trades"][1]["signal_time"], bars[1]["time"])
        self.assertEqual(result["trades"][1]["time"], bars[2]["time"])
        self.assertAlmostEqual(result["trades"][1]["signal_rate"], -0.02)
        self.assertLessEqual(result["trades"][2]["signal_rate"], -0.04)
        self.assertEqual(result["metrics"]["initial_position_count"], 1)
        self.assertEqual(result["metrics"]["add_signal_count"], 2)
        self.assertEqual(result["metrics"]["executed_add_count"], 2)
        self.assertEqual(result["metrics"]["ending_position"], 300)
        self.assertEqual(result["metrics"]["capital_turnover_value"], 17_700)
        self.assertAlmostEqual(
            result["metrics"]["capital_return"],
            -900 / 17_700,
        )

    def test_position_loss_strategy_does_not_repeat_the_same_loss_level(self):
        bars = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=98, high=98, low=97, close=97),
            bar(3, open_price=97, high=97, low=96, close=96),
        ]

        result = run_dip_buy_backtest(
            bars,
            strategy_config(
                strategy_type="position_loss",
                initial_cash=Decimal("50000"),
                take_profit_threshold=Decimal("2"),
            ),
        )

        self.assertEqual(result["metrics"]["add_signal_count"], 1)
        self.assertEqual(result["metrics"]["executed_add_count"], 1)
        self.assertEqual(
            [trade["reason"] for trade in result["trades"]],
            ["initial_position", "position_loss_add"],
        )

    def test_position_loss_strategy_skips_unaffordable_level_only_once(self):
        bars = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=98, high=98, low=98, close=98),
            bar(3, open_price=98, high=98, low=98, close=98),
        ]

        result = run_dip_buy_backtest(
            bars,
            strategy_config(
                strategy_type="position_loss",
                initial_cash=Decimal("15000"),
                take_profit_threshold=Decimal("2"),
            ),
        )

        self.assertEqual(result["metrics"]["skipped_add_count"], 1)
        self.assertEqual(result["metrics"]["add_signal_count"], 1)
        self.assertEqual(result["metrics"]["executed_add_count"], 0)
        self.assertEqual(result["metrics"]["ending_cash"], 5000)
        self.assertIsNone(result["pending_signal"])

    def test_position_loss_strategy_resets_after_liquidation_and_reenters(self):
        bars = [
            bar(0, open_price=100, high=106, low=100, close=106),
            bar(1, open_price=106, high=106, low=106, close=106),
            bar(2, open_price=105, high=105, low=105, close=105),
        ]

        result = run_dip_buy_backtest(
            bars,
            strategy_config(
                strategy_type="position_loss",
                initial_cash=Decimal("50000"),
            ),
        )

        self.assertEqual(
            [trade["reason"] for trade in result["trades"]],
            ["initial_position", "take_profit_liquidation", "initial_position"],
        )
        self.assertEqual(result["metrics"]["liquidation_count"], 1)
        self.assertEqual(result["metrics"]["initial_position_count"], 2)
        self.assertEqual(result["metrics"]["ending_position"], 100)

    def test_position_loss_strategy_requires_cash_for_initial_position(self):
        with self.assertRaisesRegex(DipBuyBacktestError, "初始资金不足"):
            run_dip_buy_backtest(
                completed_cycle_bars(),
                strategy_config(
                    strategy_type="position_loss",
                    initial_cash=Decimal("10000"),
                    min_commission=Decimal("5"),
                ),
            )

    def test_position_loss_strategy_rejects_invalid_type_and_threshold(self):
        with self.assertRaisesRegex(DipBuyBacktestError, "策略类型"):
            run_dip_buy_backtest(
                completed_cycle_bars(),
                strategy_config(strategy_type="unknown"),
            )
        with self.assertRaisesRegex(DipBuyBacktestError, "持仓亏损"):
            run_dip_buy_backtest(
                completed_cycle_bars(),
                strategy_config(position_loss_threshold=Decimal("0")),
            )

    def test_drawdown_strategy_buys_each_cumulative_level_on_next_open(self):
        bars = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=97, high=98, low=97, close=97),
            bar(3, open_price=97, high=97, low=96, close=96),
            bar(4, open_price=95, high=96, low=95, close=95),
        ]

        result = run_dip_buy_backtest(
            bars,
            strategy_config(
                strategy_type="drawdown",
                initial_cash=Decimal("50000"),
                take_profit_threshold=Decimal("2"),
            ),
        )

        self.assertEqual(result["strategy_type"], "drawdown")
        self.assertEqual(result["drawdown_threshold"], 0.02)
        self.assertEqual(
            [trade["reason"] for trade in result["trades"]],
            ["drawdown_add", "drawdown_add"],
        )
        self.assertEqual(result["trades"][0]["signal_time"], bars[1]["time"])
        self.assertEqual(result["trades"][0]["time"], bars[2]["time"])
        self.assertAlmostEqual(result["trades"][0]["signal_rate"], 0.02)
        self.assertAlmostEqual(result["trades"][1]["signal_rate"], 0.04)
        self.assertEqual(result["metrics"]["add_signal_count"], 2)
        self.assertEqual(result["metrics"]["executed_add_count"], 2)
        self.assertEqual(result["metrics"]["ending_position"], 200)
        self.assertEqual(result["metrics"]["capital_turnover_value"], 7720)
        self.assertEqual(result["metrics"]["drawdown_reference_price"], 100)
        self.assertAlmostEqual(result["metrics"]["current_price_drawdown"], 0.05)

    def test_drawdown_strategy_resets_levels_at_new_closing_high(self):
        bars = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=98, high=101, low=98, close=101),
            bar(3, open_price=101, high=101, low=98.98, close=98.98),
            bar(4, open_price=99, high=99, low=99, close=99),
        ]

        result = run_dip_buy_backtest(
            bars,
            strategy_config(
                strategy_type="drawdown",
                initial_cash=Decimal("50000"),
                take_profit_threshold=Decimal("2"),
            ),
        )

        self.assertEqual(result["metrics"]["add_signal_count"], 2)
        self.assertEqual(result["metrics"]["executed_add_count"], 2)
        self.assertEqual(
            [trade["signal_time"] for trade in result["trades"]],
            [bars[1]["time"], bars[3]["time"]],
        )
        self.assertEqual(result["metrics"]["drawdown_reference_price"], 101)

    def test_drawdown_strategy_liquidates_at_cumulative_net_profit_and_resets(self):
        bars = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=98, high=104, low=98, close=104),
            bar(3, open_price=105, high=105, low=105, close=105),
        ]

        result = run_dip_buy_backtest(
            bars,
            strategy_config(strategy_type="drawdown", initial_cash=Decimal("50000")),
        )

        self.assertEqual(
            [trade["reason"] for trade in result["trades"]],
            ["drawdown_add", "take_profit_liquidation"],
        )
        self.assertEqual(result["metrics"]["liquidation_count"], 1)
        self.assertEqual(result["metrics"]["ending_position"], 0)
        self.assertEqual(result["metrics"]["drawdown_reference_price"], 105)
        self.assertEqual(result["metrics"]["current_price_drawdown"], 0)

    def test_drawdown_strategy_rejects_invalid_threshold(self):
        with self.assertRaisesRegex(DipBuyBacktestError, "回撤买入"):
            run_dip_buy_backtest(
                completed_cycle_bars(),
                strategy_config(drawdown_threshold=Decimal("0")),
            )


class DipBuyBacktestApiTests(TestCase):
    def setUp(self):
        permission_services.ensure_builtin_permissions(sync_defaults=True)
        self.user = User.objects.create_user(username="dip_member", password="Dip-Member-2026!")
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
        }
        self.bars = completed_cycle_bars()

    def request_payload(self, **overrides) -> dict:
        payload = {
            "symbol": "600519",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "drop_threshold": "0.05",
            "take_profit_threshold": "0.05",
            "quantity_per_add": 100,
            "initial_cash": "10000",
        }
        payload.update(overrides)
        return payload

    def position_loss_request_payload(self, **overrides) -> dict:
        payload = {
            "symbol": "600519",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "position_loss_threshold": "0.02",
            "take_profit_threshold": "0.05",
            "quantity_per_add": 100,
            "initial_cash": "50000",
        }
        payload.update(overrides)
        return payload

    def drawdown_request_payload(self, **overrides) -> dict:
        payload = {
            "symbol": "600519",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "drawdown_threshold": "0.02",
            "take_profit_threshold": "0.05",
            "quantity_per_add": 100,
            "initial_cash": "50000",
        }
        payload.update(overrides)
        return payload

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_coverage_uses_dedicated_existing_data_endpoint(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.get("/api/dip-buy-backtests/coverage/600519/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["latest_close"], 101)
        self.assertEqual(response.data["suggested_start"], "2021-07-20")
        self.assertEqual(response.data["defaults"]["drop_threshold"], 0.03)
        self.assertEqual(response.data["defaults"]["strategy_type"], "daily_drop")
        self.assertEqual(response.data["defaults"]["take_profit_threshold"], 0.05)
        self.assertEqual(response.data["trading_fee_source"], "system")
        self.assertEqual(response.data["kline"]["interval"], "1d")
        self.assertEqual(response.data["kline"]["bars"], self.bars)
        self.assertEqual(query.call_args.kwargs["interval"], "1d")
        self.assertEqual(query.call_args.kwargs["start"], date(2021, 7, 20))
        self.assertEqual(query.call_args.kwargs["end"], date(2026, 7, 20))

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_position_loss_coverage_uses_its_own_endpoint_and_defaults(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.get("/api/position-loss-backtests/coverage/600519/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["defaults"]["strategy_type"], "position_loss")
        self.assertEqual(response.data["defaults"]["position_loss_threshold"], 0.02)
        self.assertNotIn("drop_threshold", response.data["defaults"])
        self.assertEqual(response.data["kline"]["bars"], self.bars)
        self.assertEqual(query.call_args.kwargs["interval"], "1d")

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_drawdown_coverage_uses_its_own_endpoint_and_defaults(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.get("/api/drawdown-buy-backtests/coverage/600519/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["defaults"]["strategy_type"], "drawdown")
        self.assertEqual(response.data["defaults"]["drawdown_threshold"], 0.02)
        self.assertNotIn("drop_threshold", response.data["defaults"])
        self.assertNotIn("position_loss_threshold", response.data["defaults"])
        self.assertEqual(response.data["kline"]["bars"], self.bars)

    @patch("apps.market_data.services.latest_complete_market_date", return_value=date(2026, 7, 20))
    def test_each_strategy_uses_its_own_market_data_prepare_and_status_endpoints(self, _latest_date):
        self.job.metadata = self.metadata
        self.job.save(update_fields=["metadata"])

        dip_prepared = self.client.post(
            "/api/dip-buy-backtests/market-data/prepare/",
            {"symbol": "600519"},
            format="json",
        )
        dip_status = self.client.get("/api/dip-buy-backtests/market-data/status/600519/")
        loss_prepared = self.client.post(
            "/api/position-loss-backtests/market-data/prepare/",
            {"symbol": "600519"},
            format="json",
        )
        loss_status = self.client.get("/api/position-loss-backtests/market-data/status/600519/")
        drawdown_prepared = self.client.post(
            "/api/drawdown-buy-backtests/market-data/prepare/",
            {"symbol": "600519"},
            format="json",
        )
        drawdown_status = self.client.get("/api/drawdown-buy-backtests/market-data/status/600519/")

        self.assertEqual(dip_prepared.status_code, 200)
        self.assertEqual(dip_status.status_code, 200)
        self.assertEqual(loss_prepared.status_code, 200)
        self.assertEqual(loss_status.status_code, 200)
        self.assertEqual(drawdown_prepared.status_code, 200)
        self.assertEqual(drawdown_status.status_code, 200)
        self.assertEqual(dip_prepared.data["id"], self.job.pk)
        self.assertEqual(loss_prepared.data["id"], self.job.pk)
        self.assertEqual(drawdown_prepared.data["id"], self.job.pk)
        self.assertEqual(
            dip_status.data["available_coverage"]["actual_end_date"],
            "2026-07-20",
        )
        self.assertEqual(
            drawdown_status.data["available_coverage"]["actual_end_date"],
            "2026-07-20",
        )
        self.assertEqual(
            loss_status.data["available_coverage"]["actual_end_date"],
            "2026-07-20",
        )

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_coverage_automatically_uses_current_user_trading_fees(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars
        TradingFeeConfig.objects.create(
            user=self.user,
            commission_rate=Decimal("0.000180"),
            min_commission=Decimal("2.50"),
            stamp_duty_rate=Decimal("0.000400"),
            slippage_rate=Decimal("0.000200"),
        )

        response = self.client.get("/api/dip-buy-backtests/coverage/600519/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["trading_fee_source"], "user")
        self.assertEqual(response.data["defaults"]["commission_rate"], 0.00018)
        self.assertEqual(response.data["defaults"]["min_commission"], 2.5)
        self.assertEqual(response.data["defaults"]["stamp_duty_rate"], 0.0004)
        self.assertEqual(response.data["defaults"]["slippage_rate"], 0.0002)

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_run_returns_metrics_curve_trades_and_execution_assumption(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.post(
            "/api/dip-buy-backtests/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["interval"], "1d")
        self.assertEqual(response.data["metrics"]["completed_cycle_count"], 1)
        self.assertIn("capital_turnover_value", response.data["metrics"])
        self.assertIn("capital_return", response.data["metrics"])
        self.assertNotIn("capital_utilization", response.data["metrics"])
        self.assertNotIn("utilized_capital_return", response.data["metrics"])
        self.assertEqual(response.data["trading_fee_source"], "system")
        self.assertEqual(response.data["trading_fees"]["commission_rate"], 0.0003)
        self.assertEqual(len(response.data["equity_curve"]), 4)
        self.assertIn("position_pnl_ratio", response.data["equity_curve"][0])
        self.assertEqual(len(response.data["trades"]), 2)
        self.assertIn("下一交易日开盘", response.data["execution_assumption"])

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_dip_buy_endpoint_cannot_switch_to_position_loss_strategy(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.post(
            "/api/dip-buy-backtests/run/",
            self.request_payload(
                strategy_type="position_loss",
                position_loss_threshold="0.02",
            ),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["strategy_type"], "daily_drop")
        self.assertEqual(response.data["trades"][0]["reason"], "daily_drop_add")

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_position_loss_endpoint_cannot_switch_to_daily_drop_strategy(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=97, high=98, low=97, close=97),
        ]

        response = self.client.post(
            "/api/position-loss-backtests/run/",
            self.position_loss_request_payload(
                strategy_type="daily_drop",
                drop_threshold="0.01",
            ),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["strategy_type"], "position_loss")
        self.assertEqual(response.data["trades"][0]["reason"], "initial_position")
        self.assertEqual(response.data["trades"][1]["reason"], "position_loss_add")

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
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
            "/api/dip-buy-backtests/run/",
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

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_run_supports_position_loss_strategy(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=97, high=98, low=97, close=97),
        ]

        response = self.client.post(
            "/api/position-loss-backtests/run/",
            self.position_loss_request_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["strategy_type"], "position_loss")
        self.assertEqual(response.data["position_loss_threshold"], 0.02)
        self.assertGreater(response.data["metrics"]["capital_turnover_value"], 0)
        self.assertIn("capital_return", response.data["metrics"])
        self.assertEqual(response.data["trades"][0]["reason"], "initial_position")
        self.assertEqual(response.data["trades"][1]["reason"], "position_loss_add")
        self.assertIn("累计档位", response.data["execution_assumption"])

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_drawdown_endpoint_is_fixed_and_returns_drawdown_metrics(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = [
            bar(0, open_price=100, high=100, low=100, close=100),
            bar(1, open_price=100, high=100, low=98, close=98),
            bar(2, open_price=97, high=98, low=97, close=97),
        ]

        response = self.client.post(
            "/api/drawdown-buy-backtests/run/",
            self.drawdown_request_payload(
                strategy_type="position_loss",
                position_loss_threshold="0.01",
            ),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["strategy_type"], "drawdown")
        self.assertEqual(response.data["drawdown_threshold"], 0.02)
        self.assertEqual(response.data["trades"][0]["reason"], "drawdown_add")
        self.assertEqual(response.data["metrics"]["drawdown_reference_price"], 100)
        self.assertAlmostEqual(response.data["metrics"]["current_price_drawdown"], 0.03)
        self.assertIn("最高收盘价", response.data["execution_assumption"])

    def test_invalid_quantity_is_rejected_before_engine(self):
        response = self.client.post(
            "/api/dip-buy-backtests/run/",
            self.request_payload(quantity_per_add=150),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("quantity_per_add", response.data)

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_amount_mode_is_available_on_shared_strategy_engine(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars
        payload = self.request_payload()
        payload.pop("quantity_per_add")
        payload["amount_per_add"] = "20000"
        payload["initial_cash"] = "50000"

        response = self.client.post(
            "/api/dip-buy-backtests/run/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["add_sizing_mode"], "amount")
        self.assertEqual(response.data["amount_per_add"], 20_000)
        self.assertIsNone(response.data["quantity_per_add"])
        self.assertGreaterEqual(response.data["trades"][0]["quantity"], 100)
        self.assertEqual(response.data["trades"][0]["quantity"] % 100, 0)

    def test_quantity_and_amount_are_mutually_exclusive(self):
        both = self.client.post(
            "/api/dip-buy-backtests/run/",
            self.request_payload(amount_per_add="20000"),
            format="json",
        )
        neither_payload = self.request_payload()
        neither_payload.pop("quantity_per_add")
        neither = self.client.post(
            "/api/dip-buy-backtests/run/",
            neither_payload,
            format="json",
        )

        self.assertEqual(both.status_code, 400)
        self.assertIn("amount_per_add", both.data)
        self.assertIn("quantity_per_add", both.data)
        self.assertEqual(neither.status_code, 400)
        self.assertIn("amount_per_add", neither.data)
        self.assertIn("quantity_per_add", neither.data)

    def test_invalid_position_loss_threshold_is_rejected_by_its_own_endpoint(self):
        invalid_threshold = self.client.post(
            "/api/position-loss-backtests/run/",
            self.position_loss_request_payload(position_loss_threshold="0"),
            format="json",
        )

        self.assertEqual(invalid_threshold.status_code, 400)
        self.assertIn("position_loss_threshold", invalid_threshold.data)

    def test_invalid_drawdown_threshold_is_rejected_by_its_own_endpoint(self):
        invalid_threshold = self.client.post(
            "/api/drawdown-buy-backtests/run/",
            self.drawdown_request_payload(drawdown_threshold="0"),
            format="json",
        )

        self.assertEqual(invalid_threshold.status_code, 400)
        self.assertIn("drawdown_threshold", invalid_threshold.data)

    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_missing_existing_data_returns_404(self, coverage):
        coverage.side_effect = MarketDataNotReadyError("尚无可查询数据")

        response = self.client.get("/api/dip-buy-backtests/coverage/000001/")

        self.assertEqual(response.status_code, 404)

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_broken_snapshot_returns_404(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.side_effect = DatasetError("日线文件不存在")

        response = self.client.post(
            "/api/dip-buy-backtests/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertIn("日线文件不存在", response.data["detail"])

    @patch("apps.dip_buy_backtest.services.query_snapshot_bars")
    @patch("apps.dip_buy_backtest.services.dataset_coverage")
    def test_over_limit_daily_query_returns_clear_error(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.side_effect = TooManyBarsError(2001, 2000)

        response = self.client.post(
            "/api/dip-buy-backtests/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["count"], 2001)

    def test_user_without_dip_buy_permission_is_denied(self):
        restricted = PermissionRole.objects.create(code="dip_restricted", name="跌幅策略受限角色")
        permission_services.assign_roles_to_user(user=self.user, role_codes=[restricted.code])

        coverage = self.client.get("/api/dip-buy-backtests/coverage/600519/")
        prepare = self.client.post(
            "/api/dip-buy-backtests/market-data/prepare/",
            {"symbol": "600519"},
            format="json",
        )
        status_response = self.client.get("/api/dip-buy-backtests/market-data/status/600519/")
        run = self.client.post(
            "/api/dip-buy-backtests/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(coverage.status_code, 403)
        self.assertEqual(prepare.status_code, 403)
        self.assertEqual(status_response.status_code, 403)
        self.assertEqual(run.status_code, 403)

    def test_user_without_position_loss_permission_is_denied(self):
        restricted = PermissionRole.objects.create(code="loss_restricted", name="持仓亏损策略受限角色")
        permission_services.assign_roles_to_user(user=self.user, role_codes=[restricted.code])

        coverage = self.client.get("/api/position-loss-backtests/coverage/600519/")
        prepare = self.client.post(
            "/api/position-loss-backtests/market-data/prepare/",
            {"symbol": "600519"},
            format="json",
        )
        status_response = self.client.get("/api/position-loss-backtests/market-data/status/600519/")
        run = self.client.post(
            "/api/position-loss-backtests/run/",
            self.position_loss_request_payload(),
            format="json",
        )

        self.assertEqual(coverage.status_code, 403)
        self.assertEqual(prepare.status_code, 403)
        self.assertEqual(status_response.status_code, 403)
        self.assertEqual(run.status_code, 403)

    def test_user_without_drawdown_buy_permission_is_denied(self):
        restricted = PermissionRole.objects.create(code="drawdown_restricted", name="回撤策略受限角色")
        permission_services.assign_roles_to_user(user=self.user, role_codes=[restricted.code])

        coverage = self.client.get("/api/drawdown-buy-backtests/coverage/600519/")
        prepare = self.client.post(
            "/api/drawdown-buy-backtests/market-data/prepare/",
            {"symbol": "600519"},
            format="json",
        )
        status_response = self.client.get("/api/drawdown-buy-backtests/market-data/status/600519/")
        run = self.client.post(
            "/api/drawdown-buy-backtests/run/",
            self.drawdown_request_payload(),
            format="json",
        )

        self.assertEqual(coverage.status_code, 403)
        self.assertEqual(prepare.status_code, 403)
        self.assertEqual(status_response.status_code, 403)
        self.assertEqual(run.status_code, 403)
