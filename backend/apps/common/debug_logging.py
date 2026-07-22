from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

DEBUG_LOG_EXTRA_KEY = "debug_log"
DEBUG_LOG_ENV = "DEBUG_LOGS_ENABLED"
DEBUG_LOG_ENV_ALIAS = "DEBUG_LOG_ENABLED"

_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}


def env_flag(name: str, default: bool = False, *, environ: Mapping[str, str] | None = None) -> bool:
    env = os.environ if environ is None else environ
    value = env.get(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in _TRUE_VALUES:
        return True
    if normalized in _FALSE_VALUES:
        return False
    return default


def _env_debug_logs_enabled(default: bool = False, *, environ: Mapping[str, str] | None = None) -> bool:
    env = os.environ if environ is None else environ
    if DEBUG_LOG_ENV in env:
        return env_flag(DEBUG_LOG_ENV, default, environ=env)
    return env_flag(DEBUG_LOG_ENV_ALIAS, default, environ=env)


def debug_logs_enabled(
    default: bool = False,
    *,
    environ: Mapping[str, str] | None = None,
    use_django_settings: bool = True,
) -> bool:
    if use_django_settings:
        try:
            from django.conf import settings

            if settings.configured and hasattr(settings, "DEBUG_LOGS_ENABLED"):
                return bool(settings.DEBUG_LOGS_ENABLED)
        except Exception:
            pass
    return _env_debug_logs_enabled(default, environ=environ)


def is_debug_log_record(record: Mapping[str, Any]) -> bool:
    extra = record.get("extra")
    return isinstance(extra, Mapping) and bool(extra.get(DEBUG_LOG_EXTRA_KEY))
