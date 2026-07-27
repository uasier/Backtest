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

from .engine import (
    DrawdownAnalysisConfig,
    DrawdownAnalysisError,
    run_drawdown_analysis,
)
from .serializers import DrawdownAnalysisRequestSerializer


def analysis_config(**overrides) -> DrawdownAnalysisConfig:
    values = {
        "drawdown_threshold": Decimal("0.05"),
        "target_return": Decimal("0.10"),
    }
    values.update(overrides)
    return DrawdownAnalysisConfig(**values)


def bar(day: int, close: float) -> dict:
    return {
        "time": 1_700_000_000 + day * 86_400,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 10_000,
    }


class DrawdownAnalysisEngineTests(SimpleTestCase):
    def test_calculates_every_day_and_first_target_trading_day(self):
        bars = [bar(0, 100), bar(1, 95), bar(2, 90), bar(3, 99), bar(4, 110)]

        result = run_drawdown_analysis(bars, analysis_config())

        self.assertEqual(len(result["daily_points"]), len(bars))
        self.assertEqual(
            [round(point["current_drawdown"], 4) for point in result["daily_points"]],
            [0, 0.05, 0.1, 0.01, 0],
        )
        self.assertEqual(
            [round(point["max_drawdown_to_date"], 4) for point in result["daily_points"]],
            [0, 0.05, 0.1, 0.1, 0.1],
        )
        self.assertEqual([point["time"] for point in result["buy_points"]], [bars[1]["time"], bars[2]["time"]])
        self.assertEqual(
            [point["trading_days_to_target"] for point in result["buy_points"]],
            [3, 1],
        )
        self.assertEqual(
            [point["target_time"] for point in result["buy_points"]],
            [bars[4]["time"], bars[3]["time"]],
        )
        self.assertEqual(result["metrics"]["buy_point_count"], 2)
        self.assertEqual(result["metrics"]["target_reached_count"], 2)
        self.assertEqual(result["metrics"]["average_trading_days"], 2)
        self.assertEqual(result["metrics"]["median_trading_days"], 2)
        self.assertEqual(result["metrics"]["min_trading_days"], 1)
        self.assertEqual(result["metrics"]["max_trading_days"], 3)

    def test_new_high_resets_current_drawdown_but_keeps_historical_maximum(self):
        bars = [bar(0, 100), bar(1, 80), bar(2, 120)]

        result = run_drawdown_analysis(bars, analysis_config(drawdown_threshold=Decimal("0.10")))

        self.assertEqual(result["daily_points"][-1]["current_drawdown"], 0)
        self.assertAlmostEqual(result["daily_points"][-1]["max_drawdown_to_date"], 0.2)
        self.assertEqual(result["daily_points"][-1]["peak_time"], bars[-1]["time"])
        self.assertEqual(result["metrics"]["max_drawdown_time"], bars[1]["time"])

    def test_unreached_points_return_null_target_and_observed_days(self):
        bars = [bar(0, 100), bar(1, 80), bar(2, 82)]

        result = run_drawdown_analysis(
            bars,
            analysis_config(
                drawdown_threshold=Decimal("0.10"),
                target_return=Decimal("0.50"),
            ),
        )

        self.assertEqual(result["metrics"]["target_reached_count"], 0)
        self.assertEqual(result["metrics"]["target_unreached_count"], 2)
        self.assertEqual(result["metrics"]["target_reached_rate"], 0)
        self.assertIsNone(result["metrics"]["average_trading_days"])
        self.assertEqual(
            [point["observed_trading_days"] for point in result["buy_points"]],
            [1, 0],
        )
        self.assertTrue(all(point["target_time"] is None for point in result["buy_points"]))
        self.assertTrue(
            all(point["trading_days_to_target"] is None for point in result["buy_points"])
        )

    def test_short_observed_points_are_reported_as_censored_not_failures(self):
        # 前一个买点用 2 个交易日达标；最后一个买点只观察了 0 天就到区间末，
        # 属于右删失样本，不能计为"未达标"，否则达标率被系统性低估。
        bars = [bar(0, 100), bar(1, 80), bar(2, 88), bar(3, 96), bar(4, 78)]

        result = run_drawdown_analysis(
            bars,
            analysis_config(
                drawdown_threshold=Decimal("0.10"),
                target_return=Decimal("0.20"),
            ),
        )

        metrics = result["metrics"]
        self.assertEqual(metrics["buy_point_count"], 3)
        self.assertEqual(metrics["target_reached_count"], 1)
        # 最后一个买点只观察了 0 天（< 历史最长达标用时 2 天），属删失样本。
        self.assertEqual(metrics["censored_count"], 1)
        # 下界口径把删失样本一并算作失败：1/3。
        self.assertAlmostEqual(metrics["target_reached_rate"], 1 / 3)
        # 排除观察时长不足的样本后：1/2，两个口径并列展示。
        self.assertEqual(metrics["target_reached_rate_resolved"], 0.5)

    def test_no_buy_points_returns_zero_summary(self):
        result = run_drawdown_analysis(
            [bar(0, 100), bar(1, 99), bar(2, 101)],
            analysis_config(drawdown_threshold=Decimal("0.50")),
        )

        self.assertEqual(result["buy_points"], [])
        self.assertEqual(result["metrics"]["buy_point_count"], 0)
        self.assertEqual(result["metrics"]["target_reached_rate"], 0)

    def test_target_lookup_uses_first_future_close_and_excludes_signal_day(self):
        bars = [bar(0, 100), bar(1, 90), bar(2, 100), bar(3, 120)]

        result = run_drawdown_analysis(
            bars,
            analysis_config(
                drawdown_threshold=Decimal("0.10"),
                target_return=Decimal("0.10"),
            ),
        )

        point = result["buy_points"][0]
        self.assertEqual(point["target_time"], bars[2]["time"])
        self.assertEqual(point["trading_days_to_target"], 1)
        self.assertEqual(point["target_close"], 100)

    def test_rejects_invalid_thresholds_and_bars(self):
        valid_bars = [bar(0, 100), bar(1, 90)]
        with self.assertRaisesRegex(DrawdownAnalysisError, "回撤阈值"):
            run_drawdown_analysis(
                valid_bars,
                analysis_config(drawdown_threshold=Decimal("0")),
            )
        with self.assertRaisesRegex(DrawdownAnalysisError, "目标收益率"):
            run_drawdown_analysis(
                valid_bars,
                analysis_config(target_return=Decimal("2.01")),
            )
        with self.assertRaisesRegex(DrawdownAnalysisError, "至少需要 2"):
            run_drawdown_analysis([bar(0, 100)], analysis_config())
        with self.assertRaisesRegex(DrawdownAnalysisError, "严格递增"):
            run_drawdown_analysis([bar(1, 100), bar(0, 90)], analysis_config())

    def test_request_fields_have_chinese_help_text(self):
        serializer = DrawdownAnalysisRequestSerializer()

        for field_name, field in serializer.fields.items():
            with self.subTest(field=field_name):
                self.assertRegex(str(field.help_text), r"[\u4e00-\u9fff]")


class DrawdownAnalysisApiTests(TestCase):
    def setUp(self):
        permission_services.ensure_builtin_permissions(sync_defaults=True)
        self.user = User.objects.create_user(username="analysis_member", password="Analysis-2026!")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.job = MarketDataExtraction.objects.create(
            symbol="510300",
            exchange="SH",
            instrument_name="沪深300ETF",
            status=MarketDataExtraction.Status.SUCCEEDED,
            requested_start=date(2021, 7, 20),
            requested_end=date(2026, 7, 20),
            actual_start=date(2021, 7, 20),
            actual_end=date(2026, 7, 20),
            dataset_path="510300.SH/snapshot",
        )
        self.metadata = {
            "instrument": {"exchange": "SH", "name": "沪深300ETF"},
            "coverage": {
                "actual_start_date": "2021-07-20",
                "actual_end_date": "2026-07-20",
                "adjustment": "未复权",
            },
        }
        self.bars = [bar(0, 100), bar(1, 90), bar(2, 100)]

    def request_payload(self, **overrides) -> dict:
        payload = {
            "symbol": "510300",
            "start": "2025-07-21",
            "end": "2026-07-20",
            "drawdown_threshold": "0.10",
            "target_return": "0.10",
        }
        payload.update(overrides)
        return payload

    @patch("apps.drawdown_analysis.services.query_snapshot_bars")
    @patch("apps.drawdown_analysis.services.dataset_coverage")
    def test_coverage_uses_independent_endpoint_and_daily_snapshot(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.get("/api/drawdown-analyses/coverage/510300/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["defaults"]["drawdown_threshold"], 0.1)
        self.assertEqual(response.data["defaults"]["target_return"], 0.1)
        self.assertEqual(response.data["kline"]["interval"], "1d")
        self.assertEqual(response.data["kline"]["bars"], self.bars)
        self.assertEqual(query.call_args.kwargs["interval"], "1d")

    @patch("apps.market_data.services.latest_complete_market_date", return_value=date(2026, 7, 20))
    def test_market_data_prepare_and_status_use_independent_endpoints(self, _latest_date):
        self.job.metadata = self.metadata
        self.job.save(update_fields=["metadata"])

        prepared = self.client.post(
            "/api/drawdown-analyses/market-data/prepare/",
            {"symbol": "510300"},
            format="json",
        )
        status_response = self.client.get(
            "/api/drawdown-analyses/market-data/status/510300/"
        )

        self.assertEqual(prepared.status_code, 200)
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(prepared.data["id"], self.job.pk)
        self.assertEqual(
            status_response.data["available_coverage"]["actual_end_date"],
            "2026-07-20",
        )

    @patch("apps.drawdown_analysis.services.query_snapshot_bars")
    @patch("apps.drawdown_analysis.services.dataset_coverage")
    def test_run_returns_daily_drawdowns_and_target_days(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.return_value = self.bars

        response = self.client.post(
            "/api/drawdown-analyses/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["bar_count"], 3)
        self.assertEqual(len(response.data["daily_points"]), 3)
        self.assertEqual(response.data["metrics"]["buy_point_count"], 1)
        self.assertEqual(response.data["buy_points"][0]["trading_days_to_target"], 1)
        self.assertIn("运行最高收盘价", response.data["analysis_assumption"])
        self.assertTrue(any("未复权" in item for item in response.data["warnings"]))

    def test_invalid_parameters_are_rejected_before_engine(self):
        drawdown = self.client.post(
            "/api/drawdown-analyses/run/",
            self.request_payload(drawdown_threshold="1"),
            format="json",
        )
        target = self.client.post(
            "/api/drawdown-analyses/run/",
            self.request_payload(target_return="0"),
            format="json",
        )

        self.assertEqual(drawdown.status_code, 400)
        self.assertIn("drawdown_threshold", drawdown.data)
        self.assertEqual(target.status_code, 400)
        self.assertIn("target_return", target.data)

    @patch("apps.drawdown_analysis.services.dataset_coverage")
    def test_missing_existing_data_returns_404(self, coverage):
        coverage.side_effect = MarketDataNotReadyError("尚无可查询数据")

        response = self.client.get("/api/drawdown-analyses/coverage/510300/")

        self.assertEqual(response.status_code, 404)
        self.assertIn("尚无可查询数据", response.data["detail"])

    @patch("apps.drawdown_analysis.services.query_snapshot_bars")
    @patch("apps.drawdown_analysis.services.dataset_coverage")
    def test_broken_snapshot_and_over_limit_return_clear_errors(self, coverage, query):
        coverage.return_value = (self.job, self.metadata)
        query.side_effect = DatasetError("日线文件不存在")
        broken = self.client.post(
            "/api/drawdown-analyses/run/",
            self.request_payload(),
            format="json",
        )
        query.side_effect = TooManyBarsError(2001, 2000)
        over_limit = self.client.post(
            "/api/drawdown-analyses/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(broken.status_code, 404)
        self.assertIn("日线文件不存在", broken.data["detail"])
        self.assertEqual(over_limit.status_code, 400)
        self.assertEqual(over_limit.data["count"], 2001)

    def test_user_without_analysis_permission_is_denied(self):
        restricted = PermissionRole.objects.create(code="analysis_restricted", name="分析受限角色")
        permission_services.assign_roles_to_user(user=self.user, role_codes=[restricted.code])

        coverage = self.client.get("/api/drawdown-analyses/coverage/510300/")
        prepare = self.client.post(
            "/api/drawdown-analyses/market-data/prepare/",
            {"symbol": "510300"},
            format="json",
        )
        status_response = self.client.get(
            "/api/drawdown-analyses/market-data/status/510300/"
        )
        run = self.client.post(
            "/api/drawdown-analyses/run/",
            self.request_payload(),
            format="json",
        )

        self.assertEqual(coverage.status_code, 403)
        self.assertEqual(prepare.status_code, 403)
        self.assertEqual(status_response.status_code, 403)
        self.assertEqual(run.status_code, 403)
