import os
import sys
from datetime import timedelta
from pathlib import Path

from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BASE_DIR.parent


def _load_env_file(path: Path) -> None:
    """加载后端本地 .env，已由系统环境注入的变量保持优先。"""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key.removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


_load_env_file(PROJECT_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return os.path.expandvars(os.getenv(name, default))


def _env_nonempty(name: str, default: str = "") -> str:
    value = _env(name, default).strip()
    return value or default


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value in (None, ""):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _default_database() -> dict:
    """默认使用本地 SQLite，显式配置时仍可连接 MySQL。"""

    engine = _env_nonempty("DATABASE_ENGINE", "sqlite").lower()
    if engine in {"sqlite", "sqlite3", "django.db.backends.sqlite3"}:
        default_path = BASE_DIR / "data" / "grid_backtest.sqlite3"
        sqlite_path = Path(_env_nonempty("SQLITE_NAME", str(default_path))).expanduser()
        if not sqlite_path.is_absolute():
            sqlite_path = PROJECT_DIR / sqlite_path
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(sqlite_path),
            "OPTIONS": {"timeout": max(1, _env_int("SQLITE_TIMEOUT_SECONDS", 20))},
        }
    if engine in {"mysql", "django.db.backends.mysql"}:
        return {
            "ENGINE": "django.db.backends.mysql",
            "NAME": _env_nonempty("MYSQL_DATABASE", "grid_backtest"),
            "USER": _env_nonempty("MYSQL_USER", "grid_backtest"),
            "PASSWORD": _env("MYSQL_PASSWORD", ""),
            "HOST": _env_nonempty("MYSQL_HOST", "127.0.0.1"),
            "PORT": _env_nonempty("MYSQL_PORT", "3306"),
            "OPTIONS": {"charset": "utf8mb4"},
            "CONN_MAX_AGE": 60,
        }
    raise ImproperlyConfigured("DATABASE_ENGINE 仅支持 sqlite 或 mysql")


APP_ENV = _env_nonempty("APP_ENV", "dev").lower()
SECRET_KEY = _env("DJANGO_SECRET_KEY", "").strip()
DEBUG = APP_ENV != "prod"
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "*").split(",") if h.strip()]
REDIS_URL = os.getenv("REDIS_URL", "").strip()
CACHE_KEY_PREFIX = os.getenv("CACHE_KEY_PREFIX", "grid-backtest").strip() or "grid-backtest"
FRONTEND_PORT = _env("FRONTEND_PORT", "40000").strip() or "40000"


def _env_enabled(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


DEBUG_LOGS_ENABLED = _env_enabled("DEBUG_LOGS_ENABLED", _env_enabled("DEBUG_LOG_ENABLED", False))


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value in (None, ""):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _running_tests() -> bool:
    command_names = {Path(item).name for item in sys.argv}
    return (
        "test" in sys.argv[1:]
        or bool(command_names & {"pytest", "py.test"})
        or bool(os.getenv("PYTEST_CURRENT_TEST"))
        or _env_enabled("DJANGO_TESTING", False)
    )


RUNNING_TESTS = _running_tests()


def _method_timing_enabled() -> bool:
    if not _env_enabled("METHOD_TIMING_ENABLED", False):
        return False
    if RUNNING_TESTS and not _env_enabled("METHOD_TIMING_ENABLE_IN_TESTS", False):
        return False
    return True


def _method_timing_force_path_prefixes() -> str:
    if RUNNING_TESTS and not _env_enabled("METHOD_TIMING_ENABLE_IN_TESTS", False):
        return ""
    return os.getenv("METHOD_TIMING_FORCE_PATH_PREFIXES", "")


def _redis_cache_enabled() -> bool:
    if not REDIS_URL:
        return False
    if RUNNING_TESTS and not _env_enabled("REDIS_CACHE_ENABLE_IN_TESTS", False):
        return False
    return True


INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "apps.common",
    "apps.accounts",
    "apps.permissions",
    "apps.metadata",
    "apps.market_data",
    "apps.grid_backtest",
    "apps.dip_buy_backtest",
    "apps.drawdown_analysis",
    "apps.backtest_shares",
    "apps.trading_fees",
]

MARKET_DATA_DIR = Path(os.getenv("MARKET_DATA_DIR", BASE_DIR / "data" / "market_data"))
MARKET_DATA_DOWNLOAD_WORKERS = max(1, min(_env_int("MARKET_DATA_DOWNLOAD_WORKERS", 4), 8))
MARKET_DATA_STALE_MINUTES = max(5, _env_int("MARKET_DATA_STALE_MINUTES", 15))

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    # trace_id 必须排在 RequestLogging 之前，否则首条日志没有 trace_id
    "apps.common.middleware.TraceIDMiddleware",
    "apps.common.middleware.RequestLoggingMiddleware",
    # 专项性能调优时启用，输出请求内项目代码方法耗时明细
    "apps.common.method_timing.MethodTimingMiddleware",
]

# Django 默认 LOGGING 会注册 console handler，禁用让 stdlib 全部走 loguru InterceptHandler
LOGGING_CONFIG = None
LOGGING = {"version": 1, "disable_existing_loggers": False}

# ── 请求日志（默认只记录元数据，避免成功请求重复解码大 body）────────────
REQUEST_LOGGING = {
    # 生产默认异步写异常响应表；测试环境保持同步，避免测试线程时序问题。
    "ABNORMAL_DB_ASYNC": _env_enabled("REQUEST_LOG_ABNORMAL_DB_ASYNC", not RUNNING_TESTS),
    # 异常响应记录默认只保留 30 天，由 cleanup_abnormal_response_logs 定期执行清理。
    "ABNORMAL_DB_RETENTION_DAYS": max(1, _env_int("REQUEST_LOG_ABNORMAL_RETENTION_DAYS", 30)),
    # 成功请求默认不输出 body/header detail；专项排查时可临时打开。
    "DETAIL_LOGS": _env_enabled("REQUEST_LOG_DETAIL_ENABLED", False),
    # 仅扫描小型 JSON 成功响应中的业务状态码，避免大响应被解码/解析。
    "BUSINESS_RESPONSE_PARSE_MAX_BYTES": _env_int("REQUEST_LOG_BUSINESS_PARSE_MAX_BYTES", 64 * 1024),
}

# ── 方法耗时埋点（默认关闭，专项调优时通过环境变量启用）──────────────
METHOD_TIMING = {
    "ENABLED": _method_timing_enabled(),
    "THRESHOLD_MS": float(os.getenv("METHOD_TIMING_THRESHOLD_MS", "20")),
    "TOP_N": int(os.getenv("METHOD_TIMING_TOP_N", "20")),
    "PATH_PREFIXES": tuple(
        item.strip() for item in os.getenv("METHOD_TIMING_PATH_PREFIXES", "/api/").split(",") if item.strip()
    ),
    "INCLUDE_MODULE_PREFIXES": tuple(
        item.strip()
        for item in os.getenv("METHOD_TIMING_INCLUDE_MODULES", "apps.,config.").split(",")
        if item.strip()
    ),
    "EXCLUDE_MODULE_PREFIXES": tuple(
        item.strip()
        for item in os.getenv(
            "METHOD_TIMING_EXCLUDE_MODULES",
            "apps.common.method_timing,apps.common.middleware,apps.common.trace,apps.common.logging_setup",
        ).split(",")
        if item.strip()
    ),
    "EXCLUDE_PATH_PARTS": tuple(
        item.strip()
        for item in os.getenv("METHOD_TIMING_EXCLUDE_PATH_PARTS", "/migrations/,/tests.py").split(",")
        if item.strip()
    ),
    # 专项排查时可用环境变量强制指定路径，即使全局开关关闭也会记录方法耗时。
    "FORCE_PATH_PREFIXES": tuple(
        item.strip() for item in _method_timing_force_path_prefixes().split(",") if item.strip()
    ),
}

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = os.getenv("TIME_ZONE", "Asia/Shanghai")

# ── 自定义用户模型 ──────────────────────────────────────────
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# ── 数据库（默认 SQLite）────────────────
DATABASES = {"default": _default_database()}

APP_CACHE_ALIAS = "default"
if _redis_cache_enabled():
    CACHES = {
        APP_CACHE_ALIAS: {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": CACHE_KEY_PREFIX,
            "TIMEOUT": 300,
        }
    }
else:
    CACHES = {
        APP_CACHE_ALIAS: {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": f"{CACHE_KEY_PREFIX}-cache",
            "KEY_PREFIX": CACHE_KEY_PREFIX,
            "TIMEOUT": 300,
        }
    }

DEFAULT_CORS_ORIGINS = ",".join(
    [
        f"http://localhost:{FRONTEND_PORT}",
        f"http://127.0.0.1:{FRONTEND_PORT}",
        "http://localhost:40000",
        "http://127.0.0.1:40000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
)


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


# ── CORS ───────────────────────────────────────────────────
CORS_ALLOWED_ORIGINS = _unique(
    _split_csv(_env("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)) + _split_csv(DEFAULT_CORS_ORIGINS)
)
CORS_ALLOW_HEADERS = list(default_headers) + [
    "x-frontend-origin",
    "x-frontend-path",
]
CORS_ALLOW_CREDENTIALS = True

# ── DRF ────────────────────────────────────────────────────
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.DatabaseBoundJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "EXCEPTION_HANDLER": "apps.common.exceptions.custom_exception_handler",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.getenv("JWT_ACCESS_MINUTES", "10080"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.getenv("JWT_REFRESH_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

JWT_DATABASE_FINGERPRINT = os.getenv("JWT_DATABASE_FINGERPRINT", "")


def _validate_production_credentials() -> None:
    """在生产进程初始化前一次性验证必填凭据。

    错误仅输出环境变量名，避免启动日志意外泄露已注入的其他凭据。
    """

    if APP_ENV != "prod":
        return

    required_credentials = {"DJANGO_SECRET_KEY": SECRET_KEY}
    placeholder_values = {"change-me", "change-me-to-a-random-secret"}
    invalid_names = sorted(
        name
        for name, value in required_credentials.items()
        if not value or value.lower() in placeholder_values
    )
    if invalid_names:
        names = ", ".join(invalid_names)
        raise ImproperlyConfigured(f"APP_ENV=prod 时必须显式配置非占位凭据: {names}")


_validate_production_credentials()

STATIC_URL = "/static/"
