from __future__ import annotations

from collections.abc import Iterable
from hashlib import sha1

from django.conf import settings
from django.core.cache import caches


def app_cache():
    """统一返回项目默认缓存后端，便于后续切换 Redis/本地缓存。"""

    return caches[getattr(settings, "APP_CACHE_ALIAS", "default")]


def cache_version_value(version_key: str) -> int:
    """读取命名空间版本号，不存在时初始化为 1。"""

    cache = app_cache()
    current = cache.get(version_key)
    if isinstance(current, int) and current > 0:
        return current
    cache.add(version_key, 1, timeout=None)
    current = cache.get(version_key)
    return current if isinstance(current, int) and current > 0 else 1


def bump_cache_version(version_key: str) -> int:
    """通过版本号递增完成失效，避免依赖后端特定的 delete_pattern。"""

    cache = app_cache()
    if cache.add(version_key, 1, timeout=None):
        return 1
    try:
        return int(cache.incr(version_key))
    except ValueError:
        cache.set(version_key, 2, timeout=None)
        return 2


def build_versioned_cache_key(
    namespace: str,
    *,
    parts: Iterable[str],
    version_keys: Iterable[str],
) -> str:
    """根据命名空间、版本号和业务参数构建稳定缓存键。"""

    versions = [str(cache_version_value(key)) for key in version_keys]
    normalized_parts = [str(part).strip() or "-" for part in parts]
    raw_key = ":".join(
        [
            namespace,
            *versions,
            *normalized_parts,
        ]
    )
    if len(raw_key) <= 200:
        return raw_key
    digest = sha1(raw_key.encode("utf-8")).hexdigest()
    return ":".join(
        [
            namespace,
            *versions,
            digest,
        ]
    )
