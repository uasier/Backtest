from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User

from .engine import GridBacktestConfig, GridBacktestError, run_grid_backtest
from .serializers import GridBacktestRequestSerializer


def backtest_config(**overrides) -> GridBacktestConfig:
    values = {
        "lower_price": Decimal("8"),
        "upper_price": Decimal("12"),
        "grid_mode": "price",
        "grid_step": Decimal("1"),
        "trade_mode": "quantity",
        "quantity_per_trade": 100,
        "amount_per_trade": None,
        "initial_position": 100,
        "initial_cash": Decimal("10000"),
        "commission_rate": Decimal("0"),
        "min_commission": Decimal("0"),
        "stamp_duty_rate": Decimal("0"),
        "slippage_rate": Decimal("0"),
    }
    values.update(overrides)
    return GridBacktestConfig(**values)


def amount_config(**overrides) -> GridBacktestConfig:
    values = {
        "trade_mode": "amount",
        "quantity_per_trade": None,
        "amount_per_trade": Decimal("10000"),
    }
    values.update(overrides)
    return backtest_config(**values)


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
    def test_upward_crossing_sells_and_records_equity(self):
        # 首根收盘 10.0，初始持仓 100：买单挂 9.0、卖单挂 11.0；第二根 high 触及 11.0 卖出。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=11.2, low=10.0, close=11.2),
            ],
            backtest_config(initial_position=100),
        )

        self.assertEqual(result["metrics"]["initial_position"], 100)
        self.assertEqual(result["metrics"]["grid_trade_count"], 1)
        self.assertEqual(result["metrics"]["sell_count"], 1)
        self.assertEqual(result["metrics"]["ending_position"], 0)
        self.assertEqual(len(result["equity_curve"]), 2)

    def test_downward_crossing_buys_one_step(self):
        # 首根收盘 10.0，买单挂 9.0；第二根 low 跌至 8.8 触发买入 100 股。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=10.0, low=8.8, close=8.9),
            ],
            backtest_config(initial_position=0),
        )

        self.assertEqual(result["metrics"]["grid_trade_count"], 1)
        self.assertEqual(result["metrics"]["buy_count"], 1)
        self.assertEqual(result["metrics"]["ending_position"], 100)

    def test_single_bar_cascade_fills_multiple_levels(self):
        # 一根大阴线跌穿 9.0 与 8.0 两档：连续买入两次后，下一买单越出下界不再挂出。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=10.0, low=7.9, close=8.0),
            ],
            backtest_config(initial_position=0, initial_cash=Decimal("100000")),
        )

        self.assertEqual(result["metrics"]["buy_count"], 2)
        self.assertEqual(result["metrics"]["ending_position"], 200)
        self.assertIsNone(result["open_orders"]["buy"])
        self.assertEqual(result["open_orders"]["sell"], 9.0)

    def test_open_orders_reported_when_no_trade_happens(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=10.5, low=9.5, close=10.0),
            ],
            backtest_config(initial_position=0),
        )

        self.assertEqual(result["open_orders"], {"buy": 9.0, "sell": 11.0})
        self.assertEqual(result["metrics"]["transaction_count"], 0)

    def test_sell_order_not_placed_beyond_upper_bound(self):
        # 首根收盘等于上界时不挂卖单，价格上冲不会产生越界成交。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=12.0, high=12.0, low=12.0, close=12.0),
                bar(2_000, open_price=12.0, high=13.5, low=12.0, close=13.0),
            ],
            backtest_config(initial_position=100),
        )

        self.assertIsNone(result["open_orders"]["sell"])
        self.assertEqual(result["metrics"]["sell_count"], 0)

    def test_percent_mode_buy_and_sell_targets(self):
        # 涨幅模式 2%：基准 100 时买单 98、卖单 102；触及 102.5 卖出后重挂。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=100.0, high=100.0, low=100.0, close=100.0),
                bar(2_000, open_price=100.0, high=102.5, low=100.0, close=102.5),
            ],
            backtest_config(
                lower_price=Decimal("50"),
                upper_price=Decimal("150"),
                grid_mode="percent",
                grid_step=Decimal("0.02"),
                initial_position=100,
            ),
        )
        self.assertEqual(result["metrics"]["sell_count"], 1)
        self.assertAlmostEqual(result["open_orders"]["buy"], 102 * 0.98, places=6)
        self.assertAlmostEqual(result["open_orders"]["sell"], 102 * 1.02, places=6)

    def test_amount_mode_trade_sizing(self):
        # 按金额下单：买单挂 9.0，10000 元可买 11 手，即 1100 股。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=10.0, low=8.8, close=8.9),
            ],
            amount_config(initial_position=0),
        )
        self.assertEqual(result["metrics"]["grid_trade_count"], 1)
        self.assertEqual(result["metrics"]["ending_position"], 1100)

    def test_amount_mode_smaller_than_one_lot_skips_order(self):
        # 单笔金额买不起一手时必须跳过委托，而不是强制按 100 股成交。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=10.0, low=8.8, close=8.9),
            ],
            amount_config(amount_per_trade=Decimal("500"), initial_position=0),
        )
        self.assertEqual(result["metrics"]["buy_count"], 0)
        self.assertEqual(result["metrics"]["ending_position"], 0)
        self.assertGreaterEqual(result["metrics"]["skipped_order_count"], 1)

    def test_cash_shortage_skips_later_grid_buy(self):
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=10.0, low=8.8, close=8.9),
            ],
            backtest_config(initial_cash=Decimal("500"), initial_position=0),
        )

        self.assertEqual(result["metrics"]["grid_trade_count"], 0)
        self.assertEqual(result["metrics"]["skipped_order_count"], 1)

    def test_exposure_metrics_expose_idle_capital(self):
        # 初始持仓 0 且从未成交时，敞口为 0、空仓占比为 1，用于说明总收益率被闲置现金稀释。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=10.1, low=9.9, close=10.0),
            ],
            backtest_config(initial_position=0),
        )

        self.assertEqual(result["metrics"]["average_exposure"], 0.0)
        self.assertEqual(result["metrics"]["flat_bar_ratio"], 1.0)
        # 完全没有动用资金，资金收益率不可解释。
        self.assertIsNone(result["metrics"]["capital_return"])

    def test_capital_return_is_undefined_when_deployed_capital_is_negligible(self):
        # 10 万本金只短暂买入 100 股约 900 元后长期空仓，分母塌缩，比值不可解释。
        result = run_grid_backtest(
            [
                bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
                bar(2_000, open_price=10.0, high=10.0, low=8.8, close=8.9),
                bar(3_000, open_price=8.9, high=11.5, low=8.9, close=11.5),
            ],
            backtest_config(initial_position=0, initial_cash=Decimal("100000")),
        )

        self.assertGreater(result["metrics"]["capital_turnover_value"], 0)
        self.assertIsNone(result["metrics"]["capital_return"])

    def test_invalid_range_and_config_fail_clearly(self):
        bars = [
            bar(1_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
            bar(2_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
        ]
        with self.assertRaises(GridBacktestError):
            run_grid_backtest(bars, backtest_config(lower_price=Decimal("11")))
        with self.assertRaises(GridBacktestError):
            run_grid_backtest(bars, backtest_config(grid_step=Decimal("0")))
        with self.assertRaises(GridBacktestError):
            run_grid_backtest(bars, backtest_config(quantity_per_trade=None))
        with self.assertRaises(GridBacktestError):
            run_grid_backtest(bars, amount_config(amount_per_trade=None))


class GridBacktestSerializerTests(SimpleTestCase):
    def payload(self, **overrides):
        payload = {
            "symbol": "600519",
            "start": "2026-07-20",
            "end": "2026-07-22",
            "lower_price": "8.0000",
            "upper_price": "12.0000",
            "grid_mode": "price",
            "price_step": "1.0000",
            "trade_mode": "quantity",
            "quantity_per_trade": 100,
            "initial_position": 100,
            "initial_cash": "10000.00",
        }
        payload.update(overrides)
        # override 为 None 表示请求中不携带该字段。
        return {key: value for key, value in payload.items() if value is not None}

    def test_mode_dependent_fields_are_required(self):
        serializer = GridBacktestRequestSerializer(data=self.payload(price_step=None))
        self.assertFalse(serializer.is_valid())
        self.assertIn("price_step", serializer.errors)

        serializer = GridBacktestRequestSerializer(
            data=self.payload(grid_mode="percent", price_step=None)
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("percent_step", serializer.errors)

        serializer = GridBacktestRequestSerializer(
            data=self.payload(trade_mode="amount", quantity_per_trade=None)
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("amount_per_trade", serializer.errors)

    def test_inactive_mode_fields_are_dropped_from_validated_data(self):
        # 分享参数快照直接保存 validated_data，可见字段必须只保留本次生效的参数。
        serializer = GridBacktestRequestSerializer(
            data=self.payload(percent_step="2.0000", amount_per_trade="10000.00")
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("percent_step", serializer.validated_data)
        self.assertNotIn("amount_per_trade", serializer.validated_data)
        self.assertNotIn("grid_count", serializer.fields)
        self.assertNotIn("quantity_per_grid", serializer.fields)


class GridBacktestApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_superuser(
            username="grid_user",
            email="grid_user@example.com",
            password="Password123!",
        )
        self.client.force_authenticate(user=self.user)

        self.metadata = {
            "symbol": "600519",
            "coverage": {
                "actual_start_date": "2020-01-02",
                "actual_end_date": "2026-07-22",
                "adjustment": "未复权",
            },
            "instrument": {"exchange": "SH", "name": "贵州茅台"},
            "ohlc": {"method": "minute_close_path_reconstruction"},
        }

        class MockJob:
            symbol = "600519"
            exchange = "SH"
            instrument_name = "贵州茅台"
            actual_start = date(2020, 1, 2)
            actual_end = date(2026, 7, 22)
            dataset_path = "snapshots/600519.parquet"

        self.job = MockJob()
        self.bars = [
            bar(1_773_968_000, open_price=10.0, high=10.0, low=10.0, close=10.0),
            bar(1_774_054_400, open_price=10.0, high=11.5, low=10.0, close=11.5),
        ]

    def request_payload(self, **overrides):
        payload = {
            "symbol": "600519",
            "start": "2026-07-20",
            "end": "2026-07-22",
            "lower_price": "8.0000",
            "upper_price": "12.0000",
            "grid_mode": "price",
            "price_step": "1.0000",
            "trade_mode": "quantity",
            "quantity_per_trade": 100,
            "initial_position": 100,
            "initial_cash": "10000.00",
        }
        payload.update(overrides)
        # override 为 None 表示请求中不携带该字段。
        return {key: value for key, value in payload.items() if value is not None}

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
        self.assertEqual(response.data["bar_count"], 2)
        self.assertEqual(response.data["metrics"]["grid_trade_count"], 1)
        self.assertIn("capital_turnover_value", response.data["metrics"])
        self.assertIn("open_orders", response.data)

    @patch("apps.grid_backtest.services.query_snapshot_bars")
    @patch("apps.grid_backtest.services.dataset_coverage")
    def test_percent_mode_request_converts_step_to_ratio(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.post(
            "/api/grid-backtests/run/",
            self.request_payload(grid_mode="percent", percent_step="10.0000", price_step=None),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        # 10% 涨幅：基准 10.0 → 卖单 11.0，第二根 high 11.5 触发一次卖出。
        self.assertEqual(response.data["metrics"]["sell_count"], 1)

    def test_invalid_quantity_is_rejected_before_engine_runs(self):
        response = self.client.post(
            "/api/grid-backtests/run/",
            self.request_payload(quantity_per_trade=150),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("quantity_per_trade", response.data)

    def test_legacy_grid_fields_are_ignored(self):
        # 旧客户端字段不再参与校验，缺少新必填字段时应返回明确错误。
        response = self.client.post(
            "/api/grid-backtests/run/",
            self.request_payload(price_step=None, grid_count=10, quantity_per_grid=100),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("price_step", response.data)
