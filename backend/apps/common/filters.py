from __future__ import annotations

from collections.abc import Mapping


def _has_value(value) -> bool:
    return value is not None and value != "" and not isinstance(value, bool)


def text_filter_value(params, param_name: str) -> str:
    value = params.get(param_name)
    if not _has_value(value):
        return ""
    return str(value).strip()


def apply_exact_filters(queryset, params, field_map: Mapping[str, str]):
    """按 query 参数到模型字段的映射追加 exact 过滤，空值保持原查询。"""

    for param_name, field_name in field_map.items():
        value = params.get(param_name)
        if _has_value(value):
            queryset = queryset.filter(**{field_name: value})
    return queryset


def apply_boolean_filters(queryset, params, field_map: Mapping[str, str]):
    """解析常见布尔文本；未知值保持原查询，避免误判为 False。"""

    for param_name, field_name in field_map.items():
        value = params.get(param_name)
        if value in (None, ""):
            continue
        normalized = str(value).strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            queryset = queryset.filter(**{field_name: True})
        elif normalized in {"0", "false", "no", "off"}:
            queryset = queryset.filter(**{field_name: False})
    return queryset


def apply_keyword_filter(queryset, params, field_name: str = "name", param_name: str = "q"):
    keyword = params.get(param_name)
    if not _has_value(keyword):
        return queryset
    return queryset.filter(**{f"{field_name}__icontains": keyword})
