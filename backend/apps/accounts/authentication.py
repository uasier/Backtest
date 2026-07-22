"""JWT 数据库指纹校验。"""

from __future__ import annotations

import time
from hashlib import sha256

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, TokenError
from rest_framework_simplejwt.tokens import Token

DATABASE_FINGERPRINT_CLAIM = "db_fp"
USERNAME_CLAIM = "username"
LOGIN_EXPIRED_MESSAGE = "登录信息已失效，请重新登录"
DATABASE_FINGERPRINT_CACHE_SECONDS = 60
_database_fingerprint_cache = {"expires_at": 0.0, "value": ""}


def _configured_database_identity() -> str:
    database = settings.DATABASES["default"]
    parts = [
        database.get("ENGINE", ""),
        database.get("HOST", ""),
        str(database.get("PORT", "")),
        database.get("NAME", ""),
        database.get("USER", ""),
    ]
    return "|".join(str(part or "") for part in parts)


def _runtime_database_identity() -> str:
    """优先读取 MySQL 实例标识，覆盖连接地址不变但实例切换的场景。"""

    database = settings.DATABASES["default"]
    engine = str(database.get("ENGINE", ""))
    if "mysql" not in engine:
        return ""
    try:
        with connection.cursor() as cursor:
            cursor.execute("select @@server_uuid, database()")
            row = cursor.fetchone()
    except Exception:
        return ""
    if not row or not row[0]:
        return ""
    parts = [
        engine,
        str(row[0] or ""),
        str(row[1] or database.get("NAME", "")),
        database.get("USER", ""),
    ]
    return "|".join(str(part or "") for part in parts)


def current_database_fingerprint() -> str:
    """生成当前数据库身份指纹，用于识别迁移前签发的旧 JWT。"""

    configured = getattr(settings, "JWT_DATABASE_FINGERPRINT", "")
    if configured:
        return str(configured)

    now = time.monotonic()
    cached = _database_fingerprint_cache["value"]
    if cached and now < _database_fingerprint_cache["expires_at"]:
        return cached

    raw = _runtime_database_identity() or _configured_database_identity()
    fingerprint = sha256(raw.encode("utf-8")).hexdigest()[:24]
    _database_fingerprint_cache["value"] = fingerprint
    _database_fingerprint_cache["expires_at"] = now + DATABASE_FINGERPRINT_CACHE_SECONDS
    return fingerprint


def stamp_token_identity(token: Token, user=None) -> Token:
    """给新签发的 access/refresh token 写入数据库指纹和用户名。"""

    token[DATABASE_FINGERPRINT_CLAIM] = current_database_fingerprint()
    if user is not None:
        token[USERNAME_CLAIM] = getattr(user, "username", "")
    return token


def validate_database_fingerprint(token: Token) -> None:
    """校验 JWT 是否属于当前数据库，迁移前旧 token 必须重新登录。"""

    expected = current_database_fingerprint()
    actual = token.get(DATABASE_FINGERPRINT_CLAIM)
    if actual != expected:
        raise TokenError("Token database fingerprint mismatch")


def validate_token_user_identity(token: Token, user) -> None:
    """校验 token 中 user_id 与 username 是否仍指向同一个本地账号。"""

    token_username = token.get(USERNAME_CLAIM)
    user_username = getattr(user, "username", None)
    if not token_username or not user_username or token_username != user_username:
        raise TokenError("Token user identity mismatch")


def validate_token_user_status(user) -> None:
    """令牌只允许仍处于启用且已审批状态的账号使用。"""

    user_model = get_user_model()
    if not getattr(user, "is_active", False):
        raise TokenError("Token user inactive")
    if getattr(user, "approval_status", None) != user_model.ApprovalStatus.APPROVED:
        raise TokenError("Token user not approved")


def user_for_token_identity(token: Token):
    """按 token 中 user_id 查找用户，并校验 username 绑定关系。"""

    user_id = token.get(settings.SIMPLE_JWT.get("USER_ID_CLAIM", "user_id"))
    if not user_id:
        raise TokenError("Token missing user id")
    user_model = get_user_model()
    try:
        user = user_model.objects.get(**{settings.SIMPLE_JWT.get("USER_ID_FIELD", "id"): user_id})
    except user_model.DoesNotExist as exc:
        raise TokenError("Token user not found") from exc
    validate_token_user_identity(token, user)
    return user


def validate_refresh_token_identity(token: Token):
    """refresh token 换发 access 前，确认数据库与用户身份仍匹配。"""

    validate_database_fingerprint(token)
    user = user_for_token_identity(token)
    validate_token_user_status(user)
    return user


class DatabaseBoundJWTAuthentication(JWTAuthentication):
    """拒绝迁移前数据库签发或 user_id/username 不匹配的 JWT。"""

    def get_user(self, validated_token):
        try:
            validate_database_fingerprint(validated_token)
        except TokenError as exc:
            raise AuthenticationFailed(
                LOGIN_EXPIRED_MESSAGE,
                code="database_changed",
            ) from exc
        user = super().get_user(validated_token)
        try:
            validate_token_user_identity(validated_token, user)
            validate_token_user_status(user)
        except TokenError as exc:
            raise AuthenticationFailed(
                _(LOGIN_EXPIRED_MESSAGE),
                code="user_identity_changed",
            ) from exc
        return user
