"""请求级日志中间件。

TraceIDMiddleware 负责请求链路标识；RequestLoggingMiddleware 负责时间、状态、
大小和已脱敏的异常上下文。TraceID 必须排在 RequestLogging 之前。

日志与异常表共用 log_sanitization 的默认强制脱敏规则，不存在回退到明文的开关。
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.db import close_old_connections
from django.http import HttpRequest, HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .log_sanitization import (
    SENSITIVE_BODY_OMITTED,
    is_sensitive_request_path,
    redact_payload,
    safe_error_message,
    safe_exception_frames,
    sanitize_file_metadata,
    sanitize_full_path,
    sanitize_headers,
    sanitize_query_params,
    sanitize_query_string,
    sanitize_request_body_text,
    sanitize_response_body_text,
)
from .trace import bound_logger, get_trace_id, new_trace_id, reset_trace_id, set_trace_id

# 截断阈值
MAX_HEADER_LEN = 4 * 1024
MAX_REQ_BODY_LEN = 4 * 1024
MAX_REQ_BODY_READ_BYTES = 64 * 1024
MAX_RESP_BODY_LEN = 16 * 1024
LARGE_RESPONSE_BODY_WARN_BYTES = 500 * 1024
DEFAULT_BUSINESS_RESPONSE_PARSE_MAX_BYTES = 64 * 1024
HEALTH_CHECK_PATHS = frozenset({"/health", "/ready"})

TRACE_HEADER_OUT = "X-Trace-Id"
TRACE_HEADER_IN = "HTTP_X_TRACE_ID"
_BUSINESS_STATUS_TOKENS = (b'"code"', b'"err_code"', b'"success"', b'"ok"')
_ABNORMAL_LOG_EXECUTOR: ThreadPoolExecutor | None = None

_BINARY_PREFIXES = ("image/", "audio/", "video/", "application/octet-stream", "application/pdf")
_TEXTLIKE_PREFIXES = (
    "application/json",
    "application/x-www-form-urlencoded",
    "text/",
    "application/xml",
)
_CODE_STATUS_CONTEXT_KEYS = frozenset(
    {
        "body",
        "detail",
        "err_msg",
        "error",
        "error_message",
        "errors",
        "log_id",
        "message",
        "msg",
        "ok",
        "status_code",
        "success",
    }
)
_CODE_STATUS_ENVELOPE_KEYS = _CODE_STATUS_CONTEXT_KEYS | {"code", "data"}


def _truncate(s: str, limit: int) -> str:
    if s is None:
        return ""
    if len(s) <= limit:
        return s
    return s[:limit] + f"...<truncated {len(s) - limit} bytes>"


def _redact_headers(items: Iterable[tuple[str, str]]) -> dict[str, str]:
    return sanitize_headers(items, max_value_length=MAX_HEADER_LEN)


def _redact_body_keys(payload):
    """保留历史内部调用名，实际规则统一由 log_sanitization 管理。"""

    return redact_payload(payload)


def _request_headers(request: HttpRequest) -> dict[str, str]:
    """从 META 提取 HTTP_* 还原成 Header 名。"""
    pairs = []
    for k, v in request.META.items():
        if k.startswith("HTTP_"):
            name = k[5:].replace("_", "-").title()
            pairs.append((name, v))
        elif k in ("CONTENT_TYPE", "CONTENT_LENGTH"):
            name = k.replace("_", "-").title()
            pairs.append((name, v))
    return _redact_headers(pairs)


def _request_files_metadata(request: HttpRequest) -> list[dict[str, object]] | None:
    try:
        files = request.FILES.items()
    except Exception:  # pragma: no cover - 上传流异常时不影响业务响应
        return None
    result = [
        {"field": name, "filename": getattr(file, "name", ""), "size": getattr(file, "size", -1)}
        for name, file in files
    ]
    return sanitize_file_metadata(result)


def _capture_request_body(
    request: HttpRequest,
    *,
    include_files: bool = False,
) -> tuple[str, list[dict[str, object]] | None]:
    """
    返回 (body 文本, files 元信息列表 or None)。
    multipart / 二进制 跳过 body，避免大文件灌入日志。
    Django 在第一次访问 request.body 后会缓存到 _body，DRF parser 仍可二次解析。
    """
    if is_sensitive_request_path(request.path):
        return SENSITIVE_BODY_OMITTED, None

    ct = (request.content_type or "").lower()
    if ct.startswith("multipart/"):
        return "<multipart, body omitted>", _request_files_metadata(request) if include_files else None
    if any(ct.startswith(p) for p in _BINARY_PREFIXES):
        return "<binary, body omitted>", None
    if ct and not any(ct.startswith(p) for p in _TEXTLIKE_PREFIXES):
        return f"<unsupported content-type: {ct}>", None

    content_length = _safe_int(request.META.get("CONTENT_LENGTH"))
    if content_length is None:
        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return "", None
        return "<body omitted, unknown content-length>", None
    if content_length > MAX_REQ_BODY_READ_BYTES:
        return f"<body omitted, content-length={content_length}>", None

    try:
        raw = request.body
    except Exception as exc:  # pragma: no cover - 流被消费等异常
        return f"<read body failed: {type(exc).__name__}>", None

    text = raw.decode("utf-8", errors="replace") if raw else ""
    sanitized = sanitize_request_body_text(text, content_type=ct, path=request.path)
    return _truncate(sanitized, MAX_REQ_BODY_LEN), None


def _capture_response_body(response: HttpResponse, *, path: str) -> str:
    if getattr(response, "streaming", False):
        return "<streaming, body omitted>"
    ct = response.get("Content-Type", "").lower()
    if any(ct.startswith(p) for p in _BINARY_PREFIXES):
        cl = response.get("Content-Length", "?")
        return f"<binary, content-length={cl}>"
    try:
        raw = response.content
    except Exception as exc:  # pragma: no cover
        return f"<read content failed: {type(exc).__name__}>"
    text = raw.decode("utf-8", errors="replace") if raw else ""
    sanitized = sanitize_response_body_text(text, content_type=ct, path=path)
    return _truncate(sanitized, MAX_RESP_BODY_LEN)


def _try_parse_json(text: str):
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _request_logging_config() -> dict:
    config = getattr(settings, "REQUEST_LOGGING", {}) or {}
    if not isinstance(config, dict):
        return {}
    return config


def _request_detail_logs_enabled() -> bool:
    return bool(_request_logging_config().get("DETAIL_LOGS", False))


def _abnormal_db_async_enabled() -> bool:
    return bool(_request_logging_config().get("ABNORMAL_DB_ASYNC", False))


def _business_response_parse_max_bytes() -> int:
    value = _request_logging_config().get(
        "BUSINESS_RESPONSE_PARSE_MAX_BYTES",
        DEFAULT_BUSINESS_RESPONSE_PARSE_MAX_BYTES,
    )
    parsed = _safe_int(value)
    if parsed is None:
        return DEFAULT_BUSINESS_RESPONSE_PARSE_MAX_BYTES
    return max(0, parsed)


def _response_may_have_business_status(response: HttpResponse, response_length: int) -> bool:
    if response.status_code >= 400 or getattr(response, "streaming", False):
        return False
    if response_length < 0 or response_length > _business_response_parse_max_bytes():
        return False
    ct = response.get("Content-Type", "").lower()
    if not ct.startswith("application/json"):
        return False
    try:
        head = bytes(response.content[:512]).lower()
    except Exception:  # pragma: no cover
        return False
    return any(token in head for token in _BUSINESS_STATUS_TOKENS)


def _is_success_code(value) -> bool:
    """判断常见业务码是否表示成功，缺失、空值和 0 都按正常结果处理。"""
    if value is None:
        return True
    if isinstance(value, bool):
        return value is False
    if isinstance(value, (int, float)):
        return value == 0
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return True
        try:
            return float(text) == 0
        except ValueError:
            return False
    return False


def _treat_code_field_as_status(response_payload) -> bool:
    """只把典型状态包里的 code 视为业务码，避免把业务对象自身的 code 字段误报成异常。"""
    if not isinstance(response_payload, dict):
        return False
    payload_keys = {str(key) for key in response_payload.keys()}
    if payload_keys & _CODE_STATUS_CONTEXT_KEYS:
        return True
    return payload_keys.issubset(_CODE_STATUS_ENVELOPE_KEYS)


def _abnormal_reasons(response: HttpResponse, response_payload) -> list[dict[str, object]]:
    """识别 HTTP 异常和业务异常，业务异常只检查顶层返回字段。"""
    reasons: list[dict[str, object]] = []
    if response.status_code >= 400:
        reasons.append({"type": "http_status", "value": response.status_code})

    if isinstance(response_payload, dict):
        for key in ("code", "err_code"):
            if key == "code" and not _treat_code_field_as_status(response_payload):
                continue
            if key in response_payload and not _is_success_code(response_payload.get(key)):
                reasons.append({"type": "business_code", "field": key, "value": response_payload.get(key)})
        for key in ("success", "ok"):
            if response_payload.get(key) is False:
                reasons.append({"type": "business_flag", "field": key, "value": False})

    return reasons


def _client_ip(request: HttpRequest) -> str:
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def _user_repr(request: HttpRequest) -> str:
    user = getattr(request, "user", None)
    if user is None:
        return "-"
    if getattr(user, "is_authenticated", False):
        return str(getattr(user, "username", user))
    return "anonymous"


def _user_info(request: HttpRequest) -> dict[str, object]:
    """提取请求人关键信息，便于从异常日志反查用户。"""
    user = getattr(request, "user", None)
    if user is None:
        return {"display": "-", "authenticated": False}
    authenticated = bool(getattr(user, "is_authenticated", False))
    info: dict[str, object] = {
        "display": _user_repr(request),
        "authenticated": authenticated,
    }
    for attr in ("id", "username"):
        value = getattr(user, attr, None)
        if value not in (None, ""):
            info[attr] = str(value)
    return info


def _query_params(request: HttpRequest) -> dict[str, list[str]]:
    return sanitize_query_params(dict(request.GET.lists()))


def _query_string(request: HttpRequest) -> str:
    return sanitize_query_string(request.META.get("QUERY_STRING", ""))


def _full_path(request: HttpRequest) -> str:
    return sanitize_full_path(request.path, request.META.get("QUERY_STRING", ""))


def _resolver_info(request: HttpRequest) -> dict[str, str]:
    match = getattr(request, "resolver_match", None)
    if not match:
        return {}
    info: dict[str, str] = {}
    if match.view_name:
        info["view_name"] = match.view_name
    if match.route:
        info["route"] = match.route
    return info


def _response_length(response: HttpResponse) -> int:
    if getattr(response, "streaming", False):
        return -1
    return len(getattr(response, "content", b""))


def _response_size_record(
    *,
    request: HttpRequest,
    response: HttpResponse,
    duration_ms: float,
    response_length: int,
) -> dict | None:
    if response_length < LARGE_RESPONSE_BODY_WARN_BYTES:
        return None
    return {
        "event": "api.response_size.large",
        "request_id": get_trace_id() or response.get(TRACE_HEADER_OUT, "-"),
        "trace_id": get_trace_id() or response.get(TRACE_HEADER_OUT, "-"),
        "request": {
            "method": request.method,
            "path": request.path,
            "full_path": _full_path(request),
            "query_string": _query_string(request),
            "query_params": _query_params(request),
            **_resolver_info(request),
        },
        "response": {
            "status_code": response.status_code,
            "content_type": response.get("Content-Type", ""),
            "length": response_length,
            "threshold": LARGE_RESPONSE_BODY_WARN_BYTES,
        },
        "duration_ms": duration_ms,
    }


def _abnormal_response_record(
    *,
    request: HttpRequest,
    response: HttpResponse,
    requested_at,
    duration_ms: float,
    req_body: str,
    files_meta: list[dict[str, object]] | None,
    resp_body: str,
) -> dict | None:
    response_payload = _try_parse_json(resp_body)
    reasons = _abnormal_reasons(response, response_payload)
    if not reasons:
        return None

    return {
        "event": "api.abnormal_response",
        "request_id": get_trace_id() or response.get(TRACE_HEADER_OUT, "-"),
        "trace_id": get_trace_id() or response.get(TRACE_HEADER_OUT, "-"),
        "requested_at": requested_at.isoformat(),
        "requester": _user_info(request),
        "request": {
            "method": request.method,
            "path": request.path,
            "full_path": _full_path(request),
            "query_string": _query_string(request),
            "query_params": _query_params(request),
            "body": req_body,
            "files": files_meta,
            "headers": _request_headers(request),
            **_resolver_info(request),
        },
        "response": {
            "status_code": response.status_code,
            "content_type": response.get("Content-Type", ""),
            "body": resp_body,
            "json": response_payload,
            "length": _response_length(response),
        },
        "client": {
            "ip": _client_ip(request),
            "user_agent": _truncate(request.META.get("HTTP_USER_AGENT", ""), MAX_HEADER_LEN),
        },
        "duration_ms": duration_ms,
        "reasons": reasons,
    }


def _safe_int(value):
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _safe_int_or_default(value, default: int = 0) -> int:
    parsed = _safe_int(value)
    return default if parsed is None else parsed


def _safe_non_negative_int(value, default: int = 0) -> int:
    parsed = _safe_int(value)
    if parsed is None:
        return default
    return max(parsed, 0)


def _first_business_code(reasons: list[dict[str, object]]) -> str:
    for reason in reasons:
        if reason.get("type") == "business_code":
            return str(reason.get("value") or "")
    return ""


def _error_message_from_payload(response_payload) -> str:
    return _truncate(safe_error_message(response_payload), MAX_RESP_BODY_LEN)


def _record_abnormal_response_to_db(record: dict) -> None:
    """把异常响应写入独立表，写入失败不能影响原始接口返回。"""
    try:
        from apps.common.models import ApiAbnormalResponseLog

        request = record["request"]
        response = record["response"]
        requester = record["requester"]
        client = record["client"]
        reasons = record["reasons"]
        response_payload = response.get("json")
        requested_at = parse_datetime(str(record.get("requested_at") or "")) or timezone.now()
        ApiAbnormalResponseLog.objects.create(
            request_id=str(record.get("request_id") or ""),
            trace_id=str(record.get("trace_id") or ""),
            requested_at=requested_at,
            requester_id=_safe_int(requester.get("id")),
            requester_username=str(requester.get("username") or ""),
            requester_display=str(requester.get("display") or ""),
            method=str(request.get("method") or ""),
            path=str(request.get("path") or "")[:512],
            full_path=str(request.get("full_path") or ""),
            query_string=str(request.get("query_string") or ""),
            query_params=request.get("query_params"),
            request_body=str(request.get("body") or ""),
            request_headers=request.get("headers"),
            request_files=request.get("files"),
            view_name=str(request.get("view_name") or "")[:256],
            route=str(request.get("route") or "")[:512],
            status_code=_safe_int_or_default(response.get("status_code"), 0),
            response_content_type=str(response.get("content_type") or "")[:128],
            response_body=str(response.get("body") or ""),
            response_json=response_payload if isinstance(response_payload, (dict, list)) else None,
            response_length=_safe_non_negative_int(response.get("length"), 0),
            reason_types=",".join(
                sorted({str(reason.get("type") or "") for reason in reasons if reason.get("type")})
            ),
            reasons=reasons,
            business_code=_first_business_code(reasons),
            error_message=_error_message_from_payload(response_payload),
            client_ip=str(client.get("ip") or "")[:64],
            user_agent=str(client.get("user_agent") or ""),
            duration_ms=float(record.get("duration_ms") or 0),
        )
    except Exception as exc:  # pragma: no cover - 监控落库失败不能影响业务响应
        bound_logger().warning(
            "api.abnormal_response.db_record_failed error_type={}",
            type(exc).__name__,
        )


def _record_abnormal_response_to_db_in_worker(record: dict) -> None:
    close_old_connections()
    try:
        _record_abnormal_response_to_db(record)
    finally:
        close_old_connections()


def _abnormal_log_executor() -> ThreadPoolExecutor:
    global _ABNORMAL_LOG_EXECUTOR
    if _ABNORMAL_LOG_EXECUTOR is None:
        _ABNORMAL_LOG_EXECUTOR = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="api-abnormal-log",
        )
    return _ABNORMAL_LOG_EXECUTOR


def _enqueue_abnormal_response_to_db(record: dict) -> None:
    if not _abnormal_db_async_enabled():
        _record_abnormal_response_to_db(record)
        return
    try:
        _abnormal_log_executor().submit(_record_abnormal_response_to_db_in_worker, record)
    except Exception as exc:  # pragma: no cover - 提交失败时降级同步写，避免丢监控
        bound_logger().warning(
            "api.abnormal_response.db_enqueue_failed error_type={}",
            type(exc).__name__,
        )
        _record_abnormal_response_to_db(record)


class TraceIDMiddleware:
    """挂载/回写 trace_id。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming = request.META.get(TRACE_HEADER_IN, "").strip()
        tid = incoming or new_trace_id()
        set_trace_id(tid)
        try:
            response = self.get_response(request)
        finally:
            # 不在 finally 里 reset，因为 ContextVar 在 WSGI worker 复用线程时
            # 会被下一个请求覆盖；显式清理确保线程切回时不残留旧值
            pass
        response[TRACE_HEADER_OUT] = tid
        reset_trace_id()
        return response


class RequestLoggingMiddleware:
    """记录请求/响应/异常。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        log = bound_logger()
        t0 = time.perf_counter()
        requested_at = timezone.now()
        detail_logs = _request_detail_logs_enabled()
        req_body, files_meta = _capture_request_body(request, include_files=detail_logs)

        log.info(
            "request.start method={} path={} query={} ip={} ua={}",
            request.method,
            request.path,
            _query_string(request),
            _client_ip(request),
            _truncate(request.META.get("HTTP_USER_AGENT", ""), MAX_HEADER_LEN),
        )
        if detail_logs:
            log.bind(
                headers=_request_headers(request),
                body=req_body,
                files=files_meta,
            ).debug("request.detail")

        response = self.get_response(request)

        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        response_length = _response_length(response)
        resp_body = ""
        abnormal_record = None
        should_capture_response_body = request.path not in HEALTH_CHECK_PATHS and (
            detail_logs
            or response.status_code >= 400
            or _response_may_have_business_status(response, response_length)
        )
        if should_capture_response_body:
            resp_body = _capture_response_body(response, path=request.path)
            abnormal_record = _abnormal_response_record(
                request=request,
                response=response,
                requested_at=requested_at,
                duration_ms=duration_ms,
                req_body=req_body,
                files_meta=files_meta,
                resp_body=resp_body,
            )
            if (
                abnormal_record
                and files_meta is None
                and (request.content_type or "").lower().startswith("multipart/")
            ):
                files_meta = _request_files_metadata(request)
                abnormal_record["request"]["files"] = files_meta
        response_size_record = _response_size_record(
            request=request,
            response=response,
            duration_ms=duration_ms,
            response_length=response_length,
        )
        log_fn = log.warning if response.status_code >= 400 else log.info
        log_fn(
            "request.end method={} path={} status={} duration_ms={} user={} resp_len={}",
            request.method,
            request.path,
            response.status_code,
            duration_ms,
            _user_repr(request),
            response_length,
        )
        if response_size_record:
            log.bind(response_size=response_size_record).warning(
                "api.response_size.large method={} path={} status={} resp_len={} threshold={} duration_ms={}",
                request.method,
                request.path,
                response.status_code,
                response_length,
                LARGE_RESPONSE_BODY_WARN_BYTES,
                duration_ms,
            )
        if abnormal_record:
            abnormal_log_fn = log.error if response.status_code >= 500 else log.warning
            abnormal_log_fn(
                "api.abnormal_response request_id={} method={} path={} status={} reasons={}",
                abnormal_record["request_id"],
                request.method,
                request.path,
                response.status_code,
                abnormal_record["reasons"],
            )
            log.bind(abnormal_response=abnormal_record).warning("api.abnormal_response.detail")
            _enqueue_abnormal_response_to_db(abnormal_record)
        if detail_logs:
            log.bind(body=resp_body).debug("response.detail")
        return response

    def process_exception(self, request: HttpRequest, exc: Exception):
        """
        DRF 自己捕获的异常会走 EXCEPTION_HANDLER，不会进这里。
        进到这里的全部是未被处理的 5xx 级异常。
        """
        bound_logger().bind(
            exception_frames=safe_exception_frames(exc),
            exception_type=type(exc).__name__,
        ).error(
            "request.exception method={} path={} exc={}",
            request.method,
            request.path,
            type(exc).__name__,
        )
        return None  # 让默认处理流程继续，返回 500
