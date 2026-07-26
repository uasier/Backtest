from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.permissions import services as permission_services
from apps.permissions.models import PermissionRole

from . import services
from .aggregation import (
    MAX_BARS,
    aggregate_daily,
    aggregate_intraday,
    reconstruct_one_minute_bars,
    select_interval,
)
from .downloader import DownloadResult, DownloadValidationError, NoTradingDaysError
from .incremental import merge_incremental_download
from .instrument import Instrument, InstrumentError, normalize_symbol, resolve_market
from .models import MarketDataExtraction
from .series import minute_end_times
from .services import latest_successful_extraction, run_extraction_job
from .storage import (
    TooManyBarsError,
    load_snapshot_raw,
    prune_dataset_snapshots,
    query_snapshot_bars,
    write_dataset_snapshot,
)

SHANGHAI = ZoneInfo("Asia/Shanghai")


def sample_raw_frame() -> pd.DataFrame:
    moments = [datetime(2026, 7, 20, 9, 31, tzinfo=SHANGHAI) + timedelta(minutes=index) for index in range(5)]
    return pd.DataFrame(
        {
            "datetime": [moment.isoformat() for moment in moments],
            "close": [10.0, 11.0, 9.0, 12.0, 8.0],
            "volume_lots": [1, 2, 3, 4, 5],
            "volume_shares": [100, 200, 300, 400, 500],
        }
    )


def sample_download_result() -> DownloadResult:
    instrument = Instrument(
        code="600519",
        market=1,
        exchange="SH",
        exchange_name="上海证券交易所",
        name="贵州茅台",
        decimal_point=2,
        volume_unit=100,
    )
    return DownloadResult(
        instrument=instrument,
        frame=sample_raw_frame(),
        daily_quality=[],
        daily_reconciliation={"checked_trading_days": 1, "mismatch_day_count": 0},
        requested_start=date(2026, 7, 20),
        requested_end=date(2026, 7, 20),
        actual_start=date(2026, 7, 20),
        actual_end=date(2026, 7, 20),
    )


def complete_day_download_result(trade_date: date, close_base: float) -> DownloadResult:
    instrument = Instrument(
        code="600519",
        market=1,
        exchange="SH",
        exchange_name="上海证券交易所",
        name="贵州茅台",
        decimal_point=2,
        volume_unit=100,
    )
    moments = minute_end_times(trade_date)
    frame = pd.DataFrame(
        {
            "datetime": [moment.isoformat() for moment in moments],
            "close": [close_base + index / 100 for index in range(240)],
            "volume_lots": [1] * 240,
            "volume_shares": [100] * 240,
        }
    )
    return DownloadResult(
        instrument=instrument,
        frame=frame,
        daily_quality=[
            {
                "trade_date": trade_date.isoformat(),
                "row_count": 240,
                "anchor_count": 240,
                "volume_lots": 240,
                "zero_volume_bar_count": 0,
            }
        ],
        daily_reconciliation={
            "checked_trading_days": 1,
            "mismatch_day_count": 0,
            "maximum_volume_difference_lots": 0,
            "mismatches": [],
        },
        requested_start=trade_date,
        requested_end=trade_date,
        actual_start=trade_date,
        actual_end=trade_date,
    )


class InstrumentTests(TestCase):
    def test_normalizes_shanghai_and_shenzhen_symbols(self):
        self.assertEqual(normalize_symbol(" 600519 "), "600519")
        self.assertEqual(resolve_market("600519")[:2], (1, "SH"))
        self.assertEqual(resolve_market("000001")[:2], (0, "SZ"))

    def test_rejects_invalid_and_unsupported_symbols(self):
        with self.assertRaises(InstrumentError):
            normalize_symbol("60051")
        with self.assertRaises(InstrumentError):
            resolve_market("920008")


class AggregationTests(TestCase):
    def test_reconstructs_minute_ohlc_and_applies_required_aggregation_rule(self):
        one_minute = reconstruct_one_minute_bars(sample_raw_frame())
        five_minute = aggregate_intraday(one_minute, 5)
        daily = aggregate_daily(one_minute)

        self.assertEqual(one_minute.iloc[0]["open"], 10.0)
        self.assertEqual(one_minute.iloc[1]["open"], 10.0)
        self.assertEqual(len(five_minute), 1)
        self.assertEqual(
            five_minute.iloc[0][["open", "high", "low", "close", "volume"]].to_dict(),
            {"open": 10.0, "high": 12.0, "low": 8.0, "close": 8.0, "volume": 1500},
        )
        self.assertEqual(daily.iloc[0]["volume"], 1500)

    def test_sixty_minute_bars_do_not_cross_the_lunch_break(self):
        trade_date = date(2026, 7, 20)
        morning = [
            datetime.combine(trade_date, datetime.min.time(), SHANGHAI).replace(hour=9, minute=31)
            + timedelta(minutes=index)
            for index in range(120)
        ]
        afternoon = [
            datetime.combine(trade_date, datetime.min.time(), SHANGHAI).replace(hour=13, minute=1)
            + timedelta(minutes=index)
            for index in range(120)
        ]
        raw = pd.DataFrame(
            {
                "datetime": [moment.isoformat() for moment in morning + afternoon],
                "close": [10 + index / 1000 for index in range(240)],
                "volume_lots": [1] * 240,
                "volume_shares": [100] * 240,
            }
        )

        bars = aggregate_intraday(reconstruct_one_minute_bars(raw), 60)

        self.assertEqual(len(bars), 4)
        self.assertEqual(
            [moment.strftime("%H:%M") for moment in bars["datetime"]],
            ["10:30", "11:30", "14:00", "15:00"],
        )
        self.assertEqual(bars["volume"].tolist(), [6000, 6000, 6000, 6000])

    def test_interval_policy_covers_day_month_year_and_five_year_views(self):
        start = date(2026, 1, 1)
        self.assertEqual(select_interval(start, start), "1m")
        self.assertEqual(select_interval(start, start + timedelta(days=30)), "15m")
        self.assertEqual(select_interval(start, start + timedelta(days=364)), "1d")
        self.assertEqual(select_interval(start, start.replace(year=2031)), "1d")


class SnapshotStorageTests(TestCase):
    def test_snapshot_writes_raw_and_all_intervals_then_filters_by_date(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            snapshot = write_dataset_snapshot(sample_download_result(), root)
            dataset_dir = root / snapshot.relative_path

            self.assertEqual(
                {path.name for path in dataset_dir.glob("*.parquet")},
                {
                    "raw.parquet",
                    "1m.parquet",
                    "5m.parquet",
                    "15m.parquet",
                    "30m.parquet",
                    "60m.parquet",
                    "1d.parquet",
                },
            )
            bars = query_snapshot_bars(
                root,
                snapshot.relative_path,
                interval="1m",
                start=date(2026, 7, 20),
                end=date(2026, 7, 20),
            )
            self.assertEqual(len(bars), 5)
            self.assertEqual(bars[-1]["close"], 8.0)
            self.assertEqual(snapshot.metadata["update"]["mode"], "full")

            with self.assertRaises(TooManyBarsError):
                query_snapshot_bars(
                    root,
                    snapshot.relative_path,
                    interval="1m",
                    start=date(2026, 7, 20),
                    end=date(2026, 7, 20),
                    max_bars=2,
                )


class SnapshotPruneTests(TestCase):
    """快照清理直接删除磁盘目录且不可恢复，重点覆盖保留与误删边界。"""

    def _make_snapshot_dirs(self, root: Path, symbol: str, names: list[str]) -> None:
        for name in names:
            target = root / symbol / name
            target.mkdir(parents=True)
            (target / "raw.parquet").write_bytes(b"x")

    def test_only_snapshots_outside_keep_list_are_removed(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self._make_snapshot_dirs(root, "510300.SH", ["a", "b", "c"])

            removed = prune_dataset_snapshots(
                root,
                "510300.SH",
                keep={"510300.SH/b", "510300.SH/c"},
            )

            self.assertEqual(removed, ["510300.SH/a"])
            self.assertFalse((root / "510300.SH" / "a").exists())
            self.assertTrue((root / "510300.SH" / "b").exists())
            self.assertTrue((root / "510300.SH" / "c").exists())

    def test_empty_keep_list_never_deletes_anything(self):
        # 保留清单为空通常意味着调用方查询异常，此时必须放弃清理而不是全量删除。
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self._make_snapshot_dirs(root, "510300.SH", ["a", "b"])

            removed = prune_dataset_snapshots(root, "510300.SH", keep=set())

            self.assertEqual(removed, [])
            self.assertTrue((root / "510300.SH" / "a").exists())
            self.assertTrue((root / "510300.SH" / "b").exists())

    def test_other_symbols_and_missing_directory_are_untouched(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self._make_snapshot_dirs(root, "510300.SH", ["a"])
            self._make_snapshot_dirs(root, "600519.SH", ["a"])

            removed = prune_dataset_snapshots(
                root,
                "510300.SH",
                keep={"510300.SH/keep-me"},
            )

            self.assertEqual(removed, ["510300.SH/a"])
            # 不得波及其他证券目录。
            self.assertTrue((root / "600519.SH" / "a").exists())
            # 目录不存在时安全返回空列表。
            self.assertEqual(
                prune_dataset_snapshots(root, "000001.SZ", keep={"000001.SZ/x"}),
                [],
            )

    def test_successful_extraction_keeps_two_latest_snapshots(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with override_settings(MARKET_DATA_DIR=root):
                paths = []
                for index in range(3):
                    job = MarketDataExtraction.objects.create(
                        symbol="510300",
                        requested_start=date(2021, 7, 20),
                        requested_end=date(2026, 7, 20),
                        status=MarketDataExtraction.Status.SUCCEEDED,
                        dataset_path=f"510300.SH/snapshot-{index}",
                        finished_at=timezone.now() + timedelta(minutes=index),
                    )
                    paths.append(job.dataset_path)
                    target = root / job.dataset_path
                    target.mkdir(parents=True)
                    (target / "raw.parquet").write_bytes(b"x")

                services._prune_stale_snapshots("510300", "510300.SH", root)

            # 仅保留最近两次成功快照，最旧的一次连同数据库指针一起清理。
            self.assertFalse((root / paths[0]).exists())
            self.assertTrue((root / paths[1]).exists())
            self.assertTrue((root / paths[2]).exists())
            self.assertEqual(
                MarketDataExtraction.objects.get(dataset_path="").dataset_path,
                "",
            )


class IncrementalMergeTests(TestCase):
    def test_appends_new_day_and_revalidates_complete_merged_frame(self):
        base = complete_day_download_result(date(2026, 7, 20), 10)
        increment = complete_day_download_result(date(2026, 7, 21), 20)

        merged = merge_incremental_download(
            base.frame,
            {"daily_reconciliation": base.daily_reconciliation},
            increment,
            requested_start=date(2026, 7, 20),
            requested_end=date(2026, 7, 21),
        )

        self.assertEqual(len(merged.download_result.frame), 480)
        self.assertEqual(merged.download_result.actual_start, date(2026, 7, 20))
        self.assertEqual(merged.download_result.actual_end, date(2026, 7, 21))
        self.assertEqual(merged.reused_row_count, 240)
        self.assertEqual(merged.downloaded_row_count, 240)
        self.assertEqual(merged.removed_row_count, 0)

    def test_trims_rows_before_new_rolling_five_year_start(self):
        base = complete_day_download_result(date(2026, 7, 20), 10)
        increment = complete_day_download_result(date(2026, 7, 21), 20)

        merged = merge_incremental_download(
            base.frame,
            {"daily_reconciliation": base.daily_reconciliation},
            increment,
            requested_start=date(2026, 7, 21),
            requested_end=date(2026, 7, 21),
        )

        self.assertEqual(len(merged.download_result.frame), 240)
        self.assertEqual(merged.reused_row_count, 0)
        self.assertEqual(merged.removed_row_count, 240)

    def test_rejects_increment_that_overlaps_existing_snapshot(self):
        base = complete_day_download_result(date(2026, 7, 20), 10)
        overlapping = complete_day_download_result(date(2026, 7, 20), 20)

        with self.assertRaises(DownloadValidationError):
            merge_incremental_download(
                base.frame,
                {"daily_reconciliation": base.daily_reconciliation},
                overlapping,
                requested_start=date(2026, 7, 20),
                requested_end=date(2026, 7, 20),
            )

    def test_rejects_incomplete_new_trading_day(self):
        base = complete_day_download_result(date(2026, 7, 20), 10)
        complete_increment = complete_day_download_result(date(2026, 7, 21), 20)
        incomplete_increment = replace(
            complete_increment,
            frame=complete_increment.frame.iloc[:-1].copy(),
        )

        with self.assertRaises(DownloadValidationError):
            merge_incremental_download(
                base.frame,
                {"daily_reconciliation": base.daily_reconciliation},
                incomplete_increment,
                requested_start=date(2026, 7, 20),
                requested_end=date(2026, 7, 21),
            )


class MarketDataApiTests(TestCase):
    def setUp(self):
        permission_services.ensure_builtin_permissions(sync_defaults=True)
        self.user = User.objects.create_user(
            username="market_member",
            password="Market-Member-2026!",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.settings_override = override_settings(MARKET_DATA_DIR=Path(self.temp_dir.name))
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)

    def create_successful_job(self) -> MarketDataExtraction:
        snapshot = write_dataset_snapshot(sample_download_result(), Path(self.temp_dir.name))
        return MarketDataExtraction.objects.create(
            symbol="600519",
            exchange="SH",
            instrument_name="贵州茅台",
            status=MarketDataExtraction.Status.SUCCEEDED,
            requested_start=date(2026, 7, 20),
            requested_end=date(2026, 7, 20),
            actual_start=date(2026, 7, 20),
            actual_end=date(2026, 7, 20),
            dataset_path=snapshot.relative_path,
            metadata=snapshot.metadata,
        )

    def create_complete_successful_job(
        self,
        trade_date: date,
        close_base: float = 10,
    ) -> MarketDataExtraction:
        result = complete_day_download_result(trade_date, close_base)
        snapshot = write_dataset_snapshot(result, Path(self.temp_dir.name))
        return MarketDataExtraction.objects.create(
            symbol="600519",
            exchange="SH",
            instrument_name="贵州茅台",
            status=MarketDataExtraction.Status.SUCCEEDED,
            requested_start=trade_date.replace(year=trade_date.year - 5),
            requested_end=trade_date,
            actual_start=trade_date,
            actual_end=trade_date,
            dataset_path=snapshot.relative_path,
            metadata=snapshot.metadata,
            finished_at=timezone.now(),
        )

    def test_extraction_api_is_async_and_idempotent_for_active_symbol(self):
        with patch("apps.market_data.services.schedule_extraction") as schedule:
            with self.captureOnCommitCallbacks(execute=True):
                created = self.client.post(
                    "/api/kline/extractions/",
                    {"symbol": "600519"},
                    format="json",
                )
            duplicate = self.client.post(
                "/api/kline/extractions/",
                {"symbol": "600519"},
                format="json",
            )

        self.assertEqual(created.status_code, 202)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(created.data["id"], duplicate.data["id"])
        schedule.assert_called_once_with(created.data["id"])

    def test_extraction_api_reuses_snapshot_already_checked_through_target_date(self):
        successful = self.create_successful_job()
        with (
            patch(
                "apps.market_data.services.latest_complete_market_date",
                return_value=date(2026, 7, 20),
            ),
            patch("apps.market_data.services.schedule_extraction") as schedule,
        ):
            response = self.client.post(
                "/api/kline/extractions/",
                {"symbol": "600519"},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], successful.pk)
        self.assertIn("已是最新", response.data["message"])
        self.assertEqual(MarketDataExtraction.objects.count(), 1)
        schedule.assert_not_called()

    def test_status_coverage_and_range_use_separate_page_endpoints(self):
        self.create_successful_job()

        status_response = self.client.get("/api/kline/extractions/600519/")
        coverage_response = self.client.get("/api/kline/600519/coverage/")
        range_response = self.client.get(
            "/api/kline/600519/",
            {"start": "2026-07-20", "end": "2026-07-20", "interval": "1m"},
        )

        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(coverage_response.status_code, 200)
        self.assertEqual(range_response.status_code, 200)
        self.assertEqual(range_response.data["count"], 5)
        self.assertEqual(range_response.data["max_bars"], MAX_BARS)
        self.assertEqual(range_response.data["ohlc_method"], "minute_close_path_reconstruction")

    def test_invalid_symbol_and_missing_dataset_return_clear_errors(self):
        invalid = self.client.post("/api/kline/extractions/", {"symbol": "ABC"}, format="json")
        missing = self.client.get(
            "/api/kline/000001/",
            {"start": "2026-07-20", "end": "2026-07-20", "interval": "1m"},
        )

        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(missing.status_code, 404)

    def test_over_limit_query_returns_suggested_interval(self):
        with patch(
            "apps.market_data.services.query_kline",
            side_effect=TooManyBarsError(2001, MAX_BARS),
        ):
            response = self.client.get(
                "/api/kline/600519/",
                {"start": "2021-07-20", "end": "2026-07-20", "interval": "1m"},
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["count"], 2001)
        self.assertEqual(response.data["suggested_interval"], "1d")

    def test_user_without_kline_permission_is_denied(self):
        restricted_role = PermissionRole.objects.create(code="restricted", name="受限角色")
        permission_services.assign_roles_to_user(
            user=self.user,
            role_codes=[restricted_role.code],
        )

        response = self.client.get(
            "/api/kline/600519/",
            {"start": "2026-07-20", "end": "2026-07-20", "interval": "1m"},
        )

        self.assertEqual(response.status_code, 403)

    def test_worker_records_failure_without_publishing_dataset(self):
        job = MarketDataExtraction.objects.create(
            symbol="600519",
            requested_start=date(2021, 7, 20),
            requested_end=date(2026, 7, 20),
        )
        with patch("apps.market_data.services.download_raw_data", side_effect=RuntimeError("节点不可用")):
            run_extraction_job(job.pk)

        job.refresh_from_db()
        self.assertEqual(job.status, MarketDataExtraction.Status.FAILED)
        self.assertIn("节点不可用", job.error)
        self.assertEqual(job.dataset_path, "")

    def test_worker_downloads_only_new_days_and_publishes_merged_snapshot(self):
        base_job = self.create_complete_successful_job(date(2026, 7, 20))
        job = MarketDataExtraction.objects.create(
            symbol="600519",
            requested_start=date(2021, 7, 21),
            requested_end=date(2026, 7, 21),
        )
        increment = complete_day_download_result(date(2026, 7, 21), 20)

        with patch(
            "apps.market_data.services.download_raw_data",
            return_value=increment,
        ) as download:
            run_extraction_job(job.pk)

        job.refresh_from_db()
        self.assertEqual(download.call_args.args[:3], ("600519", date(2026, 7, 21), date(2026, 7, 21)))
        self.assertEqual(job.status, MarketDataExtraction.Status.SUCCEEDED)
        self.assertNotEqual(job.dataset_path, base_job.dataset_path)
        self.assertEqual(len(load_snapshot_raw(Path(self.temp_dir.name), job.dataset_path)), 480)
        self.assertEqual(job.metadata["update"]["mode"], "incremental")
        self.assertEqual(job.metadata["update"]["base_snapshot"], base_job.dataset_path)
        self.assertEqual(job.metadata["update"]["downloaded_row_count"], 240)
        self.assertEqual(job.completed_days, 1)
        self.assertIn("新增 1 个交易日", job.message)

    def test_worker_reuses_snapshot_when_increment_range_has_no_trading_days(self):
        base_job = self.create_complete_successful_job(date(2026, 7, 24))
        job = MarketDataExtraction.objects.create(
            symbol="600519",
            requested_start=date(2021, 7, 26),
            requested_end=date(2026, 7, 26),
        )

        with patch(
            "apps.market_data.services.download_raw_data",
            side_effect=NoTradingDaysError("周末无交易日"),
        ) as download:
            run_extraction_job(job.pk)

        job.refresh_from_db()
        self.assertEqual(download.call_args.args[:3], ("600519", date(2026, 7, 25), date(2026, 7, 26)))
        self.assertEqual(job.status, MarketDataExtraction.Status.SUCCEEDED)
        self.assertEqual(job.dataset_path, base_job.dataset_path)
        self.assertEqual(job.metadata["update"]["mode"], "no_change")
        self.assertEqual(job.metadata["coverage"]["requested_end_date"], "2026-07-26")
        self.assertIn("没有新增交易日", job.message)
        self.assertEqual(latest_successful_extraction("600519").pk, job.pk)

    def test_increment_failure_keeps_previous_successful_snapshot_queryable(self):
        base_job = self.create_complete_successful_job(date(2026, 7, 20))
        job = MarketDataExtraction.objects.create(
            symbol="600519",
            requested_start=date(2021, 7, 21),
            requested_end=date(2026, 7, 21),
        )

        with patch(
            "apps.market_data.services.download_raw_data",
            side_effect=RuntimeError("增量节点不可用"),
        ):
            run_extraction_job(job.pk)

        job.refresh_from_db()
        self.assertEqual(job.status, MarketDataExtraction.Status.FAILED)
        self.assertEqual(latest_successful_extraction("600519").pk, base_job.pk)
        bars = query_snapshot_bars(
            Path(self.temp_dir.name),
            latest_successful_extraction("600519").dataset_path,
            interval="1m",
            start=date(2026, 7, 20),
            end=date(2026, 7, 20),
        )
        self.assertEqual(len(bars), 240)

    def test_database_rejects_two_active_jobs_for_the_same_symbol(self):
        MarketDataExtraction.objects.create(
            symbol="600519",
            requested_start=date(2021, 7, 20),
            requested_end=date(2026, 7, 20),
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            MarketDataExtraction.objects.create(
                symbol="600519",
                requested_start=date(2021, 7, 20),
                requested_end=date(2026, 7, 20),
            )

    @override_settings(MARKET_DATA_STALE_MINUTES=5)
    def test_stale_queued_job_is_rescheduled_instead_of_failed(self):
        # 排队任务等待期间不刷新 updated_at，超时只代表前面有长任务或执行器
        # 队列因进程重启丢失，应重新提交执行而不是误判为失败。
        stale = MarketDataExtraction.objects.create(
            symbol="600519",
            requested_start=date(2021, 7, 20),
            requested_end=date(2026, 7, 20),
        )
        MarketDataExtraction.objects.filter(pk=stale.pk).update(
            updated_at=timezone.now() - timedelta(minutes=6)
        )

        with patch("apps.market_data.services.schedule_extraction") as schedule:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    "/api/kline/extractions/",
                    {"symbol": "600519"},
                    format="json",
                )

        stale.refresh_from_db()
        # 排队任务被原样保留并重新提交执行，因此按"复用既有任务"返回 200。
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], stale.pk)
        self.assertEqual(stale.status, MarketDataExtraction.Status.QUEUED)
        self.assertIn("重新排队", stale.message)
        schedule.assert_called_once_with(stale.pk)

    @override_settings(MARKET_DATA_STALE_MINUTES=5)
    def test_stale_running_job_is_failed_before_retry_is_created(self):
        stale = MarketDataExtraction.objects.create(
            symbol="600519",
            requested_start=date(2021, 7, 20),
            requested_end=date(2026, 7, 20),
            status=MarketDataExtraction.Status.RUNNING,
        )
        MarketDataExtraction.objects.filter(pk=stale.pk).update(
            updated_at=timezone.now() - timedelta(minutes=6)
        )

        with patch("apps.market_data.services.schedule_extraction"):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    "/api/kline/extractions/",
                    {"symbol": "600519"},
                    format="json",
                )

        stale.refresh_from_db()
        self.assertEqual(response.status_code, 202)
        self.assertNotEqual(response.data["id"], stale.pk)
        self.assertEqual(stale.status, MarketDataExtraction.Status.FAILED)
        self.assertIn("进程中断", stale.error)
