"""请求与响应日志的统一脱敏规则。"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from urllib.parse import parse_qsl, urlencode

REDACTED_VALUE = "<redacted>"
OMITTED_VALUE = "<omitted>"
SENSITIVE_BODY_OMITTED = "<sensitive body omitted>"
SENSITIVE_RESPONSE_BODY_OMITTED = "<sensitive response body omitted>"
INVALID_JSON_BODY_OMITTED = "<invalid json body omitted>"

MAX_REDACTION_DEPTH = 12
MAX_CONTAINER_ITEMS = 100
MAX_QUERY_VALUE_LENGTH = 4 * 1024
MAX_PAYLOAD_TEXT_LENGTH = 16 * 1024
MAX_EXCEPTION_FRAMES = 20

_SENSITIVE_FIELD_FRAGMENTS = (
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "csrf",
    "password",
    "privatekey",
    "secret",
    "signature",
    "token",
)
_SENSITIVE_EXACT_FIELDS = {
    "access",
    "bearer",
    "refresh",
    "ticket",
}
_SENSITIVE_QUERY_EXACT_FIELDS = _SENSITIVE_EXACT_FIELDS | {
    "code",
    "key",
    "sig",
}
_FORM_VALUE_ALLOWLIST = {
    "action",
    "status",
    "type",
}

_SENSITIVE_REQUEST_PATHS = {
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/refresh",
    "/api/auth/logout",
    "/api/auth/change-password",
    "/api/register",
    "/api/login",
    "/api/logout",
    "/api/change-password",
}
_PASSWORD_RESET_PATH = re.compile(r"^/api/system/users/\d+/reset-password$")
_SAFE_MARKER_PREFIXES = (
    "<binary,",
    "<body omitted,",
    "<invalid json body omitted>",
    "<multipart,",
    "<non-json ",
    "<read body failed:",
    "<sensitive body omitted>",
    "<sensitive response body omitted>",
    "<unsupported content-type:",
)


def _compact_field_name(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def _truncate(value: object, limit: int) -> str:
    text = str(value or "")
    if len(text) <= limit:
        return text
    return text[:limit] + f"...<truncated {len(text) - limit} bytes>"


def is_sensitive_field(name: object, *, query: bool = False) -> bool:
    """按字段名识别认证材料，同时兼容下划线、连字符和驼峰形式。"""

    compact = _compact_field_name(name)
    exact_fields = _SENSITIVE_QUERY_EXACT_FIELDS if query else _SENSITIVE_EXACT_FIELDS
    return compact in exact_fields or any(fragment in compact for fragment in _SENSITIVE_FIELD_FRAGMENTS)


def is_sensitive_request_path(path: str) -> bool:
    """认证、令牌和密码操作路径不记录任何请求体。"""

    normalized = str(path or "").rstrip("/") or "/"
    return (
        normalized in _SENSITIVE_REQUEST_PATHS
        or bool(_PASSWORD_RESET_PATH.fullmatch(normalized))
    )


def redact_payload(payload, *, depth: int = 0):
    """递归脱敏 JSON 容器，并限制深度和条目数以避免日志放大。"""

    if depth >= MAX_REDACTION_DEPTH:
        return "<max-depth>"
    if isinstance(payload, Mapping):
        result = {}
        for index, (key, value) in enumerate(payload.items()):
            if index >= MAX_CONTAINER_ITEMS:
                result["<truncated_items>"] = max(len(payload) - MAX_CONTAINER_ITEMS, 0)
                break
            key_text = str(key)
            result[key_text] = (
                REDACTED_VALUE if is_sensitive_field(key_text) else redact_payload(value, depth=depth + 1)
            )
        return result
    if isinstance(payload, (list, tuple)):
        result = [redact_payload(value, depth=depth + 1) for value in payload[:MAX_CONTAINER_ITEMS]]
        if len(payload) > MAX_CONTAINER_ITEMS:
            result.append({"<truncated_items>": len(payload) - MAX_CONTAINER_ITEMS})
        return result
    if isinstance(payload, str):
        return _truncate(payload, MAX_PAYLOAD_TEXT_LENGTH)
    return payload


def sanitize_headers(items: Iterable[tuple[object, object]], *, max_value_length: int) -> dict[str, str]:
    """脱敏请求头，输出保留原头名便于排查。"""

    result: dict[str, str] = {}
    for index, (name, value) in enumerate(items):
        if index >= MAX_CONTAINER_ITEMS:
            result["<truncated_headers>"] = "too many headers"
            break
        name_text = str(name)
        result[name_text] = (
            REDACTED_VALUE
            if is_sensitive_field(name_text, query=True)
            else _truncate(value, max_value_length)
        )
    return result


def sanitize_query_params(params: Mapping[object, object]) -> dict[str, list[str]]:
    """脱敏已解析的查询参数，统一输出为多值列表。"""

    result: dict[str, list[str]] = {}
    for index, (key, raw_values) in enumerate(params.items()):
        if index >= MAX_CONTAINER_ITEMS:
            result["<truncated_params>"] = ["too many query parameters"]
            break
        key_text = str(key)
        values = raw_values if isinstance(raw_values, (list, tuple)) else [raw_values]
        values = values[:MAX_CONTAINER_ITEMS]
        if is_sensitive_field(key_text, query=True):
            result[key_text] = [REDACTED_VALUE for _ in values] or [REDACTED_VALUE]
        else:
            result[key_text] = [_sanitize_possible_url(value) for value in values]
    return result


def sanitize_query_string(query_string: str) -> str:
    """解析并重建查询字符串，避免 full_path 继续携带明文令牌。"""

    text = str(query_string or "")
    if not text:
        return ""
    try:
        pairs = parse_qsl(text, keep_blank_values=True, max_num_fields=MAX_CONTAINER_ITEMS)
    except ValueError:
        return "<query omitted: too many fields>"
    sanitized_pairs = []
    for key, value in pairs:
        sanitized_pairs.append(
            (
                key,
                REDACTED_VALUE if is_sensitive_field(key, query=True) else _sanitize_possible_url(value),
            )
        )
    return _truncate(urlencode(sanitized_pairs, doseq=True), MAX_QUERY_VALUE_LENGTH)


def _sanitize_possible_url(value: object) -> str:
    text = _truncate(value, MAX_QUERY_VALUE_LENGTH)
    if "?" not in text:
        return text
    prefix, nested_query = text.split("?", 1)
    if "=" not in nested_query:
        return text
    return f"{prefix}?{sanitize_query_string(nested_query)}"


def sanitize_full_path(path: str, query_string: str) -> str:
    sanitized_query = sanitize_query_string(query_string)
    return f"{path}?{sanitized_query}" if sanitized_query else str(path or "")


def _content_type(value: str) -> str:
    return str(value or "").split(";", 1)[0].strip().lower()


def _is_safe_marker(text: str) -> bool:
    return any(text.startswith(prefix) for prefix in _SAFE_MARKER_PREFIXES)


def sanitize_request_body_text(text: str, *, content_type: str, path: str) -> str:
    """脱敏已读取的请求体；非 JSON/form 内容不保留原文。"""

    if is_sensitive_request_path(path):
        return SENSITIVE_BODY_OMITTED
    body = str(text or "")
    if not body:
        return ""
    if _is_safe_marker(body):
        return body

    media_type = _content_type(content_type)
    if media_type == "application/json" or media_type.endswith("+json"):
        try:
            payload = json.loads(body)
        except ValueError:
            return INVALID_JSON_BODY_OMITTED
        return json.dumps(redact_payload(payload), ensure_ascii=False, separators=(",", ":"))
    if media_type == "application/x-www-form-urlencoded":
        return _sanitize_form_body(body)
    return f"<non-json request body omitted: {media_type or 'missing content-type'}>"


def _sanitize_form_body(body: str) -> str:
    result: dict[str, list[str]] = {}
    try:
        pairs = parse_qsl(body, keep_blank_values=True, max_num_fields=MAX_CONTAINER_ITEMS)
    except ValueError:
        return "<form body omitted: too many fields>"
    for key, value in pairs:
        compact = _compact_field_name(key)
        if is_sensitive_field(key, query=True):
            safe_value = REDACTED_VALUE
        elif compact in _FORM_VALUE_ALLOWLIST:
            safe_value = _truncate(value, MAX_QUERY_VALUE_LENGTH)
        else:
            safe_value = OMITTED_VALUE
        result.setdefault(key, []).append(safe_value)
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def sanitize_response_body_text(text: str, *, content_type: str, path: str = "") -> str:
    """响应只保留脱敏 JSON，其他类型不保留可能回显请求秘密的原文。"""

    if is_sensitive_request_path(path):
        return SENSITIVE_RESPONSE_BODY_OMITTED
    body = str(text or "")
    if not body:
        return ""
    if _is_safe_marker(body):
        return body

    media_type = _content_type(content_type)
    if media_type == "application/json" or media_type.endswith("+json"):
        try:
            payload = json.loads(body)
        except ValueError:
            return "<invalid json response body omitted>"
        return json.dumps(redact_payload(payload), ensure_ascii=False, separators=(",", ":"))
    return f"<non-json response body omitted: {media_type or 'missing content-type'}>"


def sanitize_file_metadata(value) -> list[dict[str, object]] | None:
    """上传日志只保留字段名和大小，文件名属于用户可控文本，默认省略。"""

    if not isinstance(value, (list, tuple)):
        return None
    result: list[dict[str, object]] = []
    for item in value[:MAX_CONTAINER_ITEMS]:
        if not isinstance(item, Mapping):
            continue
        size = item.get("size", -1)
        if isinstance(size, bool) or not isinstance(size, int):
            size = -1
        result.append(
            {
                "field": _truncate(item.get("field", ""), 256),
                "filename": OMITTED_VALUE,
                "size": size,
            }
        )
    return result or None


def safe_error_message(response_payload) -> str:
    """只从已脱敏的响应 JSON 中提取错误文本。"""

    if not isinstance(response_payload, Mapping):
        return ""
    for key in ("detail", "msg", "message", "err_msg", "error_message", "error"):
        value = response_payload.get(key)
        if value not in (None, ""):
            return str(value)
    return ""


def safe_exception_frames(exc: BaseException) -> list[dict[str, object]]:
    """仅保留 traceback 的文件、函数和行号，不记录异常正文、源码行或局部变量。"""

    frames: list[dict[str, object]] = []
    traceback = exc.__traceback__
    while traceback is not None:
        code = traceback.tb_frame.f_code
        path_parts = str(code.co_filename).replace("\\", "/").split("/")
        frames.append(
            {
                "file": "/".join(path_parts[-3:]),
                "function": code.co_name,
                "line": traceback.tb_lineno,
            }
        )
        traceback = traceback.tb_next
    return frames[-MAX_EXCEPTION_FRAMES:]
