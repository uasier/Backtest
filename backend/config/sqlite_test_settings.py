"""本地自动化测试设置：使用 SQLite，避免依赖外部 MySQL。"""

from .settings import *  # noqa: F403

SECRET_KEY = "django-insecure-grid-backtest-sqlite-tests-only-2026-not-for-production"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
