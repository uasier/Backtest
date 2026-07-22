"""清理并脱敏历史接口异常响应记录。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.common.log_sanitization import (
    redact_payload,
    safe_error_message,
    sanitize_file_metadata,
    sanitize_full_path,
    sanitize_headers,
    sanitize_query_params,
    sanitize_query_string,
    sanitize_request_body_text,
    sanitize_response_body_text,
)
from apps.common.models import ApiAbnormalResponseLog

DEFAULT_RETENTION_DAYS = 30
DEFAULT_BATCH_SIZE = 500
MAX_RETENTION_DAYS = 3650
MAX_BATCH_SIZE = 5000
MAX_HEADER_VALUE_LENGTH = 4 * 1024

SANITIZED_FIELDS = (
    "full_path",
    "query_string",
    "query_params",
    "request_body",
    "request_headers",
    "request_files",
    "response_body",
    "response_json",
    "error_message",
)


def _configured_retention_days() -> int:
    config = getattr(settings, "REQUEST_LOGGING", {}) or {}
    if not isinstance(config, Mapping):
        return DEFAULT_RETENTION_DAYS
    value = config.get("ABNORMAL_DB_RETENTION_DAYS", DEFAULT_RETENTION_DAYS)
    if isinstance(value, bool):
        return DEFAULT_RETENTION_DAYS
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return DEFAULT_RETENTION_DAYS
    return min(max(parsed, 1), MAX_RETENTION_DAYS)


def _validate_positive_option(name: str, value, *, maximum: int) -> int:
    if isinstance(value, bool):
        raise CommandError(f"{name} 必须是 1 到 {maximum} 的整数")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise CommandError(f"{name} 必须是 1 到 {maximum} 的整数") from exc
    if not 1 <= parsed <= maximum:
        raise CommandError(f"{name} 必须是 1 到 {maximum} 的整数")
    return parsed


def _request_content_type(headers) -> str:
    if not isinstance(headers, Mapping):
        return ""
    for name, value in headers.items():
        if str(name).lower() == "content-type":
            return str(value or "")
    return ""


def _query_from_full_path(full_path: str) -> str:
    _path, separator, query = str(full_path or "").partition("?")
    return query if separator else ""


def _sanitize_stored_query_params(value):
    if not isinstance(value, Mapping):
        return None
    return sanitize_query_params(value)


def sanitized_log_fields(row: ApiAbnormalResponseLog) -> dict[str, object]:
    """使用实时日志同一规则生成历史记录安全字段。"""

    request_content_type = _request_content_type(row.request_headers)
    query_source = str(row.query_string or "") or _query_from_full_path(row.full_path)
    query_string = sanitize_query_string(query_source)
    response_json = redact_payload(row.response_json) if isinstance(row.response_json, (dict, list)) else None
    error_message = safe_error_message(response_json)

    return {
        "full_path": sanitize_full_path(row.path, query_source),
        "query_string": query_string,
        "query_params": _sanitize_stored_query_params(row.query_params),
        "request_body": sanitize_request_body_text(
            row.request_body,
            content_type=request_content_type,
            path=row.path,
        ),
        "request_headers": (
            sanitize_headers(row.request_headers.items(), max_value_length=MAX_HEADER_VALUE_LENGTH)
            if isinstance(row.request_headers, Mapping)
            else None
        ),
        "request_files": sanitize_file_metadata(row.request_files),
        "response_body": sanitize_response_body_text(
            row.response_body,
            content_type=row.response_content_type,
            path=row.path,
        ),
        "response_json": response_json,
        "error_message": error_message,
    }


def _changed_fields(row: ApiAbnormalResponseLog, values: Mapping[str, object]) -> list[str]:
    return [field for field, value in values.items() if getattr(row, field) != value]


class Command(BaseCommand):
    help = "预览或执行接口异常响应日志的留存清理与历史脱敏"

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="确认删除超期记录并脱敏保留记录；默认只预览",
        )
        parser.add_argument(
            "--retention-days",
            type=int,
            default=None,
            help="保留天数，默认读取 REQUEST_LOG_ABNORMAL_RETENTION_DAYS",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=DEFAULT_BATCH_SIZE,
            help=f"脱敏批大小，范围 1-{MAX_BATCH_SIZE}",
        )

    def handle(self, *args, **options):
        retention_option = options["retention_days"]
        retention_days = _validate_positive_option(
            "--retention-days",
            _configured_retention_days() if retention_option is None else retention_option,
            maximum=MAX_RETENTION_DAYS,
        )
        batch_size = _validate_positive_option(
            "--batch-size",
            options["batch_size"],
            maximum=MAX_BATCH_SIZE,
        )
        confirm = bool(options["confirm"])
        cutoff = timezone.now() - timedelta(days=retention_days)
        expired_count = ApiAbnormalResponseLog.objects.filter(requested_at__lt=cutoff).count()
        retained = ApiAbnormalResponseLog.objects.filter(requested_at__gte=cutoff).order_by("id")
        sanitize_count = self._count_rows_needing_sanitization(retained.iterator(chunk_size=batch_size))

        self.stdout.write(
            "异常响应日志清理预览："
            f"retention_days={retention_days} expired={expired_count} "
            f"retained_need_sanitize={sanitize_count} confirm={confirm}"
        )
        if not confirm:
            self.stdout.write(self.style.WARNING("dry-run 完成，未修改任何数据"))
            return

        with transaction.atomic():
            deleted_count, _ = ApiAbnormalResponseLog.objects.filter(requested_at__lt=cutoff).delete()
        sanitized_count = self._sanitize_retained_rows(cutoff=cutoff, batch_size=batch_size)
        self.stdout.write(
            self.style.SUCCESS(f"异常响应日志清理完成：deleted={deleted_count} sanitized={sanitized_count}")
        )

    @staticmethod
    def _count_rows_needing_sanitization(rows) -> int:
        count = 0
        for row in rows:
            if _changed_fields(row, sanitized_log_fields(row)):
                count += 1
        return count

    @staticmethod
    def _sanitize_retained_rows(*, cutoff, batch_size: int) -> int:
        sanitized_count = 0
        last_id = 0
        while True:
            rows = list(
                ApiAbnormalResponseLog.objects.filter(
                    requested_at__gte=cutoff,
                    id__gt=last_id,
                ).order_by("id")[:batch_size]
            )
            if not rows:
                break
            last_id = rows[-1].id
            changed_rows = []
            for row in rows:
                values = sanitized_log_fields(row)
                changed_fields = _changed_fields(row, values)
                if not changed_fields:
                    continue
                for field in changed_fields:
                    setattr(row, field, values[field])
                changed_rows.append(row)
            if changed_rows:
                with transaction.atomic():
                    ApiAbnormalResponseLog.objects.bulk_update(changed_rows, SANITIZED_FIELDS)
                sanitized_count += len(changed_rows)
        return sanitized_count
