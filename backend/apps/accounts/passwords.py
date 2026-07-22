"""账号密码策略与历史编码识别。"""

from __future__ import annotations

from django.contrib.auth.hashers import identify_hasher, is_password_usable
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


def account_password_errors(raw_password: str, *, user=None) -> list[str]:
    """使用 settings 中的 Django 标准校验器，统一返回可展示的错误消息。"""

    try:
        validate_password(raw_password, user=user)
    except ValidationError as exc:
        return list(exc.messages)
    return []


def has_supported_password_encoding(encoded_password: object) -> bool:
    """判断数据库值是 unusable 标记或当前 Django 可识别的密码哈希。"""

    value = str(encoded_password or "")
    if not is_password_usable(value):
        return True
    try:
        hasher = identify_hasher(value)
        hasher.safe_summary(value)
    except (IndexError, TypeError, ValueError):
        return False
    return True
