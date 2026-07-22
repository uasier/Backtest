from uuid import uuid4

from django.conf import settings
from django.core.cache import caches
from django.db import connections
from django.http import JsonResponse


def liveness(request):
    """仅确认 Web 进程仍能响应请求。"""

    return JsonResponse({"status": "ok"})


def _database_ready() -> bool:
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)
    except Exception:
        return False


def _cache_ready() -> bool:
    cache = caches[getattr(settings, "APP_CACHE_ALIAS", "default")]
    key = f"readiness:{uuid4().hex}"
    value = uuid4().hex
    try:
        cache.set(key, value, timeout=5)
        return cache.get(key) == value
    except Exception:
        return False
    finally:
        try:
            cache.delete(key)
        except Exception:
            # 清理失败不覆盖前面的探测结果，下一次探测会使用新的随机键。
            pass


def readiness(request):
    """确认数据库与缓存均可读写，供容器编排判断是否接流量。"""

    checks = {
        "database": "ok" if _database_ready() else "failed",
        "cache": "ok" if _cache_ready() else "failed",
    }
    ready = all(value == "ok" for value in checks.values())
    return JsonResponse(
        {"status": "ok" if ready else "unavailable", "checks": checks},
        status=200 if ready else 503,
    )
