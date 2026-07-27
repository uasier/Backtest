from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.forms.models import model_to_dict
from django.http import JsonResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.common.backtest_metrics import CapitalTurnoverTracker
from apps.common.exceptions import custom_exception_handler
from apps.common.log_sanitization import (
    INVALID_JSON_BODY_OMITTED,
    MAX_CONTAINER_ITEMS,
    MAX_PAYLOAD_TEXT_LENGTH,
    OMITTED_VALUE,
    REDACTED_VALUE,
    SENSITIVE_BODY_OMITTED,
    SENSITIVE_RESPONSE_BODY_OMITTED,
    redact_payload,
    sanitize_full_path,
    sanitize_query_params,
    sanitize_request_body_text,
    sanitize_response_body_text,
)
from apps.common.middleware import (
    MAX_REQ_BODY_READ_BYTES,
    RequestLoggingMiddleware,
    _capture_request_body,
    _record_abnormal_response_to_db,
)
from apps.common.models import ApiAbnormalResponseLog
from apps.common.trace import reset_trace_id, set_trace_id

REQUEST_LOGGING_TEST_CONFIG = {
    "ABNORMAL_DB_ASYNC": False,
    "ABNORMAL_DB_RETENTION_DAYS": 30,
    "BUSINESS_RESPONSE_PARSE_MAX_BYTES": 64 * 1024,
    "DETAIL_LOGS": False,
}


class CapitalTurnoverTrackerTests(SimpleTestCase):
    def test_calculates_fifo_notional_days_for_sold_and_open_lots(self):
        tracker = CapitalTurnoverTracker()
        tracker.record_buy(timestamp=0, notional=Decimal("1000"), quantity=100)
        tracker.record_sell(timestamp=86_400, quantity=50)

        metrics = tracker.calculate(
            start_timestamp=0,
            end_timestamp=3 * 86_400,
            total_profit=Decimal("150"),
        )

        self.assertEqual(metrics.capital_turnover_value, Decimal("750"))
        self.assertEqual(metrics.capital_return, Decimal("0.2"))

    def test_same_day_round_trip_counts_one_holding_day(self):
        tracker = CapitalTurnoverTracker()
        tracker.record_buy(timestamp=0, notional=Decimal("1000"), quantity=100)
        tracker.record_sell(timestamp=0, quantity=100)

        metrics = tracker.calculate(
            start_timestamp=0,
            end_timestamp=0,
            total_profit=Decimal("100"),
        )

        self.assertEqual(metrics.capital_turnover_value, Decimal("1000"))
        self.assertEqual(metrics.capital_return, Decimal("0.1"))

    def test_multiple_lots_use_fifo_when_sale_crosses_lot_boundary(self):
        tracker = CapitalTurnoverTracker()
        tracker.record_buy(timestamp=0, notional=Decimal("1000"), quantity=100)
        tracker.record_buy(timestamp=86_400, notional=Decimal("2000"), quantity=100)
        tracker.record_sell(timestamp=2 * 86_400, quantity=150)

        metrics = tracker.calculate(
            start_timestamp=0,
            end_timestamp=3 * 86_400,
            total_profit=Decimal("400"),
        )

        self.assertEqual(metrics.capital_turnover_value, Decimal("2000"))
        self.assertEqual(metrics.capital_return, Decimal("0.2"))

    def test_no_purchase_leaves_capital_return_undefined(self):
        # 没有动用任何资金时不存在"资金收益率"，返回 None 而不是看似精确的 0。
        metrics = CapitalTurnoverTracker().calculate(
            start_timestamp=0,
            end_timestamp=86_400,
            total_profit=Decimal("-100"),
        )

        self.assertEqual(metrics.capital_turnover_value, Decimal("0"))
        self.assertIsNone(metrics.capital_return)

    def test_negligible_turnover_against_reference_capital_is_undefined(self):
        # 只短暂持有极小仓位、其余时间空仓时，分母塌缩会把比值放大成无意义的数，
        # 传入参考本金后应判定为不可解释。
        tracker = CapitalTurnoverTracker()
        tracker.record_buy(timestamp=0, notional=Decimal("100"), quantity=100)
        tracker.record_sell(timestamp=86_400, quantity=100)

        metrics = tracker.calculate(
            start_timestamp=0,
            end_timestamp=86_400 * 400,
            total_profit=Decimal("500"),
            reference_capital=Decimal("100000"),
        )

        self.assertGreater(metrics.capital_turnover_value, Decimal("0"))
        self.assertIsNone(metrics.capital_return)

    def test_meaningful_turnover_still_reports_capital_return(self):
        tracker = CapitalTurnoverTracker()
        tracker.record_buy(timestamp=0, notional=Decimal("10000"), quantity=1000)

        metrics = tracker.calculate(
            start_timestamp=0,
            end_timestamp=86_400,
            total_profit=Decimal("2000"),
            reference_capital=Decimal("100000"),
        )

        self.assertEqual(metrics.capital_turnover_value, Decimal("10000"))
        self.assertEqual(metrics.capital_return, Decimal("0.2"))

    def test_rejects_invalid_trade_boundaries(self):
        tracker = CapitalTurnoverTracker()
        with self.assertRaisesRegex(ValueError, "买入数量"):
            tracker.record_buy(timestamp=0, notional=Decimal("100"), quantity=0)
        with self.assertRaisesRegex(ValueError, "买入成交额"):
            tracker.record_buy(timestamp=0, notional=Decimal("0"), quantity=100)

        tracker.record_buy(timestamp=86_400, notional=Decimal("100"), quantity=100)
        with self.assertRaisesRegex(ValueError, "超过"):
            tracker.record_sell(timestamp=86_400, quantity=200)
        with self.assertRaisesRegex(ValueError, "不能早于"):
            tracker.record_sell(timestamp=0, quantity=100)
        with self.assertRaisesRegex(ValueError, "回测日期"):
            tracker.calculate(
                start_timestamp=2 * 86_400,
                end_timestamp=3 * 86_400,
                total_profit=Decimal("0"),
            )

        closed_tracker = CapitalTurnoverTracker()
        closed_tracker.record_buy(timestamp=0, notional=Decimal("100"), quantity=100)
        closed_tracker.record_sell(timestamp=86_400, quantity=100)
        with self.assertRaisesRegex(ValueError, "回测日期"):
            closed_tracker.calculate(
                start_timestamp=0,
                end_timestamp=0,
                total_profit=Decimal("0"),
            )


class CapturingLogger:
    """保留结构化 extra 的最小 loguru 测试替身。"""

    def __init__(self, records=None, extra=None, options=None):
        self.records = [] if records is None else records
        self.extra = {} if extra is None else extra
        self.options = {} if options is None else options

    def bind(self, **extra):
        return type(self)(self.records, {**self.extra, **extra}, self.options)

    def opt(self, **options):
        return type(self)(self.records, self.extra, {**self.options, **options})

    def _write(self, level: str, message: str, args) -> None:
        try:
            rendered = message.format(*args)
        except (IndexError, KeyError, ValueError):
            rendered = message
        self.records.append(
            {
                "extra": self.extra,
                "level": level,
                "message": rendered,
                "options": self.options,
            }
        )

    def debug(self, message, *args):
        self._write("DEBUG", message, args)

    def info(self, message, *args):
        self._write("INFO", message, args)

    def warning(self, message, *args):
        self._write("WARNING", message, args)

    def error(self, message, *args):
        self._write("ERROR", message, args)


def _serialized(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True)


class LogSanitizationUnitTests(SimpleTestCase):
    def test_recursive_json_redaction_preserves_safe_context(self):
        payload = {
            "message": "校验失败",
            "nested": {
                "accessToken": "access-secret",
                "items": [{"password": "password-secret", "status": "invalid"}],
            },
        }

        sanitized = redact_payload(payload)

        self.assertEqual(sanitized["message"], "校验失败")
        self.assertEqual(sanitized["nested"]["accessToken"], REDACTED_VALUE)
        self.assertEqual(sanitized["nested"]["items"][0]["password"], REDACTED_VALUE)
        self.assertEqual(sanitized["nested"]["items"][0]["status"], "invalid")
        self.assertNotIn("access-secret", _serialized(sanitized))
        self.assertNotIn("password-secret", _serialized(sanitized))

    def test_auth_path_omits_request_and_response_body(self):
        request_body = sanitize_request_body_text(
            '{"password":"auth-secret"}',
            content_type="application/json",
            path="/api/auth/login/",
        )
        response_body = sanitize_response_body_text(
            '{"detail":"auth-secret"}',
            content_type="application/json",
            path="/api/auth/login/",
        )

        self.assertEqual(request_body, SENSITIVE_BODY_OMITTED)
        self.assertEqual(response_body, SENSITIVE_RESPONSE_BODY_OMITTED)

    def test_form_only_keeps_allowlisted_values(self):
        sanitized = sanitize_request_body_text(
            "status=invalid&action=retry&password=form-secret&note=private-note",
            content_type="application/x-www-form-urlencoded",
            path="/api/items/",
        )
        payload = json.loads(sanitized)

        self.assertEqual(payload["status"], ["invalid"])
        self.assertEqual(payload["action"], ["retry"])
        self.assertEqual(payload["password"], [REDACTED_VALUE])
        self.assertEqual(payload["note"], [OMITTED_VALUE])
        self.assertNotIn("form-secret", sanitized)
        self.assertNotIn("private-note", sanitized)

    def test_non_json_and_invalid_json_never_keep_original_text(self):
        non_json = sanitize_request_body_text(
            "plain-secret",
            content_type="text/plain",
            path="/api/items/",
        )
        invalid_json = sanitize_request_body_text(
            '{"password":"broken-secret"',
            content_type="application/json",
            path="/api/items/",
        )

        self.assertNotIn("plain-secret", non_json)
        self.assertEqual(invalid_json, INVALID_JSON_BODY_OMITTED)

    def test_query_and_full_path_redact_direct_and_nested_credentials(self):
        params = sanitize_query_params(
            {
                "status": ["invalid"],
                "token": ["query-secret"],
                "redirect": ["https://example.test/callback?ticket=nested-secret&mode=view"],
            }
        )
        full_path = sanitize_full_path(
            "/api/items/",
            "status=invalid&token=query-secret&redirect=https%3A%2F%2Fexample.test%2Fcallback%3Fticket%3Dnested-secret",
        )

        serialized = _serialized({"params": params, "full_path": full_path})
        self.assertIn("invalid", serialized)
        self.assertNotIn("query-secret", serialized)
        self.assertNotIn("nested-secret", serialized)

    def test_request_capture_skips_large_and_unknown_length_bodies(self):
        factory = RequestFactory()
        large_request = factory.post(
            "/api/items/",
            data=b"large-secret",
            content_type="application/json",
        )
        large_request.META["CONTENT_LENGTH"] = str(MAX_REQ_BODY_READ_BYTES + 1)
        unknown_request = factory.post(
            "/api/items/",
            data=b"unknown-secret",
            content_type="application/json",
        )
        unknown_request.META.pop("CONTENT_LENGTH", None)

        large_body, _ = _capture_request_body(large_request)
        unknown_body, _ = _capture_request_body(unknown_request)

        self.assertIn("content-length", large_body)
        self.assertIn("unknown content-length", unknown_body)
        self.assertNotIn("large-secret", large_body)
        self.assertNotIn("unknown-secret", unknown_body)

    def test_redaction_has_stable_depth_boundary(self):
        payload = "leaf"
        for index in range(20):
            payload = {f"level_{index}": payload}

        sanitized = redact_payload(payload)

        self.assertIn("<max-depth>", _serialized(sanitized))

    def test_redaction_limits_text_and_excessive_form_or_query_fields(self):
        oversized_text = "x" * (MAX_PAYLOAD_TEXT_LENGTH + 50)
        too_many_fields = "&".join(f"field_{index}=value" for index in range(MAX_CONTAINER_ITEMS + 1))

        payload = redact_payload({"message": oversized_text})
        form = sanitize_request_body_text(
            too_many_fields,
            content_type="application/x-www-form-urlencoded",
            path="/api/items/",
        )
        full_path = sanitize_full_path("/api/items/", too_many_fields)

        self.assertIn("<truncated 50 bytes>", payload["message"])
        self.assertEqual(form, "<form body omitted: too many fields>")
        self.assertNotIn("field_100", full_path)
        self.assertIn("query omitted", full_path)

    def test_exception_handler_does_not_render_secret_bearing_exception(self):
        logger = CapturingLogger()
        request = RequestFactory().post("/api/items/")

        with patch("apps.common.exceptions.bound_logger", return_value=logger):
            try:
                raise ValidationError({"password": "exception-secret"})
            except ValidationError as exc:
                response = custom_exception_handler(exc, {"request": request})

        self.assertEqual(response.status_code, 400)
        logged = _serialized(logger.records)
        self.assertNotIn("exception-secret", logged)
        self.assertNotIn('"exception": true', logged)
        self.assertIn("exception_frames", logged)
        self.assertIn("ValidationError", logged)


@override_settings(REQUEST_LOGGING=REQUEST_LOGGING_TEST_CONFIG)
class RequestLoggingSanitizationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.logger = CapturingLogger()
        self.middleware_logger_patch = patch(
            "apps.common.middleware.bound_logger",
            return_value=self.logger,
        )
        self.exception_logger_patch = patch(
            "apps.common.exceptions.bound_logger",
            return_value=self.logger,
        )
        self.middleware_logger_patch.start()
        self.exception_logger_patch.start()
        self.addCleanup(self.middleware_logger_patch.stop)
        self.addCleanup(self.exception_logger_patch.stop)

    def _assert_latest_record_is_safe(
        self,
        *,
        path: str,
        status_code: int,
        trace_id: str,
        secrets: list[str],
    ) -> ApiAbnormalResponseLog:
        row = ApiAbnormalResponseLog.objects.filter(path=path).latest("id")
        database_text = _serialized(model_to_dict(row))
        application_log_text = _serialized(self.logger.records)
        for secret in secrets:
            self.assertNotIn(secret, database_text)
            self.assertNotIn(secret, application_log_text)
        self.assertEqual(row.status_code, status_code)
        self.assertEqual(row.trace_id, trace_id)
        self.assertEqual(row.request_id, trace_id)
        self.assertEqual(row.path, path)
        self.assertIn("http_status", row.reason_types)
        self.assertEqual(row.request_body, SENSITIVE_BODY_OMITTED)
        self.assertEqual(row.response_body, SENSITIVE_RESPONSE_BODY_OMITTED)
        return row

    def test_login_400_omits_authentication_material_from_logs_and_database(self):
        response = self.client.post(
            "/api/auth/login/?token=login-query-secret&status=invalid",
            {"password": "login-password-secret", "username": "missing-login-user"},
            format="json",
            HTTP_AUTHORIZATION="Bearer login-header-secret",
            HTTP_COOKIE="sessionid=login-cookie-secret",
            HTTP_X_TRACE_ID="trace-login-400",
        )

        self.assertEqual(response.status_code, 400)
        row = self._assert_latest_record_is_safe(
            path="/api/auth/login/",
            status_code=400,
            trace_id="trace-login-400",
            secrets=[
                "login-query-secret",
                "login-password-secret",
                "login-header-secret",
                "login-cookie-secret",
            ],
        )
        self.assertEqual(row.request_headers["Authorization"], REDACTED_VALUE)
        self.assertEqual(row.request_headers["Cookie"], REDACTED_VALUE)
        self.assertEqual(row.query_params["status"], ["invalid"])
        self.assertEqual(row.query_params["token"], [REDACTED_VALUE])

    def test_refresh_401_omits_refresh_token_from_logs_and_database(self):
        response = self.client.post(
            "/api/auth/refresh/",
            {"refresh": "refresh-token-secret"},
            format="json",
            HTTP_AUTHORIZATION="Bearer refresh-header-secret",
            HTTP_X_TRACE_ID="trace-refresh-401",
        )

        self.assertEqual(response.status_code, 401)
        self._assert_latest_record_is_safe(
            path="/api/auth/refresh/",
            status_code=401,
            trace_id="trace-refresh-401",
            secrets=["refresh-token-secret", "refresh-header-secret"],
        )

    def test_business_422_keeps_safe_context_and_redacts_nested_secrets(self):
        request_secret = "business-request-secret"
        response_secret = "business-response-secret"
        request = RequestFactory().post(
            "/api/items/?ticket=business-query-secret&status=invalid",
            data=json.dumps(
                {
                    "password": request_secret,
                    "safe_context": "sample-code-invalid",
                }
            ),
            content_type="application/json",
            HTTP_AUTHORIZATION="Bearer business-header-secret",
        )

        def response_view(_request):
            return JsonResponse(
                {
                    "code": "VALIDATION_FAILED",
                    "message": "可保留的校验上下文",
                    "result": {
                        "field": "sample_code",
                        "access_token": response_secret,
                    },
                },
                status=422,
            )

        set_trace_id("trace-business-422")
        self.addCleanup(reset_trace_id)
        response = RequestLoggingMiddleware(response_view)(request)

        self.assertEqual(response.status_code, 422)
        row = ApiAbnormalResponseLog.objects.get(trace_id="trace-business-422")
        combined = _serialized(
            {
                "database": model_to_dict(row),
                "logs": self.logger.records,
            }
        )
        for secret in (
            request_secret,
            response_secret,
            "business-query-secret",
            "business-header-secret",
        ):
            self.assertNotIn(secret, combined)
        self.assertIn("sample-code-invalid", row.request_body)
        self.assertEqual(row.response_json["message"], "可保留的校验上下文")
        self.assertEqual(row.response_json["result"]["field"], "sample_code")
        self.assertEqual(row.response_json["result"]["access_token"], REDACTED_VALUE)
        self.assertEqual(row.business_code, "VALIDATION_FAILED")
        self.assertEqual(row.error_message, "可保留的校验上下文")
        self.assertEqual(row.query_params["status"], ["invalid"])
        self.assertEqual(row.query_params["ticket"], [REDACTED_VALUE])

    def test_database_write_failure_only_logs_exception_type(self):
        record = {
            "client": {"ip": "127.0.0.1", "user_agent": "test"},
            "duration_ms": 1,
            "reasons": [{"type": "http_status", "value": 422}],
            "request": {"method": "POST", "path": "/api/test"},
            "requester": {},
            "response": {"status_code": 422},
        }

        with patch(
            "apps.common.models.ApiAbnormalResponseLog.objects.create",
            side_effect=RuntimeError("database-write-secret"),
        ):
            _record_abnormal_response_to_db(record)

        logged = _serialized(self.logger.records)
        self.assertIn("RuntimeError", logged)
        self.assertNotIn("database-write-secret", logged)


@override_settings(REQUEST_LOGGING=REQUEST_LOGGING_TEST_CONFIG)
class CleanupAbnormalResponseLogsCommandTests(TestCase):
    def _create_raw_row(self, *, requested_at, request_id: str) -> ApiAbnormalResponseLog:
        return ApiAbnormalResponseLog.objects.create(
            request_id=request_id,
            trace_id=request_id,
            requested_at=requested_at,
            method="POST",
            path="/api/items/",
            full_path="/api/items/?token=history-query-secret&status=invalid",
            query_string="token=history-query-secret&status=invalid",
            query_params={"status": ["invalid"], "token": ["history-query-secret"]},
            request_body=json.dumps(
                {
                    "password": "history-password-secret",
                    "safe_context": "history-safe-context",
                }
            ),
            request_headers={
                "Authorization": "Bearer history-header-secret",
                "Content-Type": "application/json",
                "Cookie": "sessionid=history-cookie-secret",
            },
            request_files=[
                {
                    "field": "attachment",
                    "filename": "history-file-secret.txt",
                    "size": 12,
                }
            ],
            status_code=422,
            response_content_type="application/json",
            response_body=json.dumps(
                {
                    "message": "history-safe-message",
                    "secret": "history-response-secret",
                }
            ),
            response_json={
                "message": "history-safe-message",
                "secret": "history-response-secret",
            },
            error_message="history-error-secret",
        )

    def test_dry_run_does_not_modify_or_echo_historical_secrets(self):
        row = self._create_raw_row(
            requested_at=timezone.now(),
            request_id="recent-dry-run",
        )
        output = StringIO()

        call_command("cleanup_abnormal_response_logs", stdout=output)

        row.refresh_from_db()
        self.assertIn("history-password-secret", row.request_body)
        self.assertIn("retained_need_sanitize=1", output.getvalue())
        self.assertIn("dry-run", output.getvalue())
        self.assertNotIn("history-password-secret", output.getvalue())

    def test_confirm_deletes_expired_rows_and_sanitizes_retained_rows(self):
        expired = self._create_raw_row(
            requested_at=timezone.now() - timedelta(days=31),
            request_id="expired-row",
        )
        retained = self._create_raw_row(
            requested_at=timezone.now(),
            request_id="retained-row",
        )
        output = StringIO()

        call_command(
            "cleanup_abnormal_response_logs",
            confirm=True,
            retention_days=30,
            batch_size=1,
            stdout=output,
        )

        self.assertFalse(ApiAbnormalResponseLog.objects.filter(pk=expired.pk).exists())
        retained.refresh_from_db()
        serialized = _serialized(model_to_dict(retained))
        for secret in (
            "history-query-secret",
            "history-password-secret",
            "history-header-secret",
            "history-cookie-secret",
            "history-file-secret",
            "history-response-secret",
            "history-error-secret",
        ):
            self.assertNotIn(secret, serialized)
            self.assertNotIn(secret, output.getvalue())
        self.assertIn("history-safe-context", retained.request_body)
        self.assertEqual(retained.request_headers["Authorization"], REDACTED_VALUE)
        self.assertEqual(retained.request_headers["Cookie"], REDACTED_VALUE)
        self.assertEqual(retained.request_files[0]["filename"], OMITTED_VALUE)
        self.assertEqual(retained.response_json["message"], "history-safe-message")
        self.assertEqual(retained.response_json["secret"], REDACTED_VALUE)
        self.assertEqual(retained.error_message, "history-safe-message")
        self.assertIn("deleted=1", output.getvalue())
        self.assertIn("sanitized=1", output.getvalue())

        second_output = StringIO()
        call_command("cleanup_abnormal_response_logs", confirm=True, stdout=second_output)
        self.assertIn("sanitized=0", second_output.getvalue())

    def test_invalid_retention_and_batch_boundaries_fail_without_writes(self):
        row = self._create_raw_row(
            requested_at=timezone.now(),
            request_id="invalid-options",
        )

        with self.assertRaises(CommandError):
            call_command(
                "cleanup_abnormal_response_logs",
                confirm=True,
                retention_days=0,
                stdout=StringIO(),
            )
        with self.assertRaises(CommandError):
            call_command(
                "cleanup_abnormal_response_logs",
                confirm=True,
                batch_size=5001,
                stdout=StringIO(),
            )

        row.refresh_from_db()
        self.assertIn("history-password-secret", row.request_body)
