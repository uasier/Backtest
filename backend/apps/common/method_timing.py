from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Callable

from django.conf import settings
from django.http import HttpRequest

from apps.common.middleware import _truncate
from apps.common.trace import bound_logger


@dataclass(frozen=True)
class MethodTimingConfig:
    """方法耗时埋点配置，默认通过 settings.METHOD_TIMING 注入。"""

    enabled: bool = False
    threshold_ms: float = 20.0
    top_n: int = 20
    path_prefixes: tuple[str, ...] = ("/api/",)
    force_path_prefixes: tuple[str, ...] = ()
    include_module_prefixes: tuple[str, ...] = ("apps.", "config.")
    exclude_module_prefixes: tuple[str, ...] = (
        "apps.common.method_timing",
        "apps.common.middleware",
        "apps.common.trace",
        "apps.common.logging_setup",
    )
    exclude_path_parts: tuple[str, ...] = ("/migrations/", "/tests.py")


@dataclass
class _StackItem:
    frame_id: int
    key: tuple[str, int, str, str]
    started_at: float
    child_seconds: float = 0.0


@dataclass
class _TimingStat:
    module: str
    method: str
    file: str
    line: int
    calls: int = 0
    total_seconds: float = 0.0
    self_seconds: float = 0.0
    max_seconds: float = 0.0

    def add(self, total_seconds: float, self_seconds: float) -> None:
        self.calls += 1
        self.total_seconds += total_seconds
        self.self_seconds += max(0.0, self_seconds)
        self.max_seconds = max(self.max_seconds, total_seconds)


def _as_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default


def _as_float(value, default: float) -> float:
    if value in (None, ""):
        return default
    if isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value, default: int) -> int:
    if value in (None, ""):
        return default
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_tuple(value, default: tuple[str, ...]) -> tuple[str, ...]:
    if value in (None, ""):
        return default
    if isinstance(value, str):
        values = tuple(item.strip() for item in value.split(",") if item.strip())
        return values or default
    if not isinstance(value, (list, tuple, set)):
        return default
    return tuple(str(item).strip() for item in value if str(item).strip())


def load_method_timing_config() -> MethodTimingConfig:
    raw = getattr(settings, "METHOD_TIMING", {}) or {}
    return MethodTimingConfig(
        enabled=_as_bool(raw.get("ENABLED"), False),
        threshold_ms=max(0.0, _as_float(raw.get("THRESHOLD_MS"), 20.0)),
        top_n=max(1, _as_int(raw.get("TOP_N"), 20)),
        path_prefixes=_as_tuple(raw.get("PATH_PREFIXES"), ("/api/",)),
        force_path_prefixes=_as_tuple(raw.get("FORCE_PATH_PREFIXES"), ()),
        include_module_prefixes=_as_tuple(raw.get("INCLUDE_MODULE_PREFIXES"), ("apps.", "config.")),
        exclude_module_prefixes=_as_tuple(
            raw.get("EXCLUDE_MODULE_PREFIXES"),
            (
                "apps.common.method_timing",
                "apps.common.middleware",
                "apps.common.trace",
                "apps.common.logging_setup",
            ),
        ),
        exclude_path_parts=_as_tuple(raw.get("EXCLUDE_PATH_PARTS"), ("/migrations/", "/tests.py")),
    )


class MethodTimingRecorder:
    """基于 sys.setprofile 统计当前请求线程内的项目代码方法耗时。"""

    def __init__(self, config: MethodTimingConfig, project_root: Path | None = None):
        self.config = config
        self.project_root = Path(project_root or settings.BASE_DIR).resolve()
        self._stack: list[_StackItem] = []
        self._stats: dict[tuple[str, int, str, str], _TimingStat] = {}
        self._previous_profile: Callable | None = None
        self._running = False

    def start(self) -> None:
        self._previous_profile = sys.getprofile()
        sys.setprofile(self._profile)
        self._running = True

    def stop(self) -> None:
        if not self._running:
            return
        sys.setprofile(self._previous_profile)
        self._running = False

    def should_track_frame(self, frame: FrameType) -> bool:
        module = str(frame.f_globals.get("__name__") or "")
        if not module.startswith(self.config.include_module_prefixes):
            return False
        if module.startswith(self.config.exclude_module_prefixes):
            return False

        filename = frame.f_code.co_filename
        if not filename:
            return False
        normalized = filename.replace("\\", "/")
        return not any(part in normalized for part in self.config.exclude_path_parts)

    def _profile(self, frame: FrameType, event: str, arg) -> None:
        if self._previous_profile is not None:
            self._previous_profile(frame, event, arg)
        if event == "call":
            self._on_call(frame)
        elif event == "return":
            self._on_return(frame)

    def _on_call(self, frame: FrameType) -> None:
        if not self.should_track_frame(frame):
            return
        key = self._frame_key(frame)
        self._stack.append(_StackItem(id(frame), key, time.perf_counter()))

    def _on_return(self, frame: FrameType) -> None:
        frame_id = id(frame)
        if not self._stack or self._stack[-1].frame_id != frame_id:
            return

        item = self._stack.pop()
        total_seconds = max(0.0, time.perf_counter() - item.started_at)
        self_seconds = total_seconds - item.child_seconds
        if self._stack:
            self._stack[-1].child_seconds += total_seconds

        stat = self._stats.get(item.key)
        if stat is None:
            filename, line, module, method = item.key
            stat = _TimingStat(
                module=module,
                method=method,
                file=self._relative_file(filename),
                line=line,
            )
            self._stats[item.key] = stat
        stat.add(total_seconds, self_seconds)

    def _frame_key(self, frame: FrameType) -> tuple[str, int, str, str]:
        module = str(frame.f_globals.get("__name__") or "")
        code = frame.f_code
        method = code.co_name
        if "self" in frame.f_locals:
            method = f"{frame.f_locals['self'].__class__.__name__}.{method}"
        elif "cls" in frame.f_locals:
            method = f"{getattr(frame.f_locals['cls'], '__name__', 'cls')}.{method}"
        return (code.co_filename, code.co_firstlineno, module, method)

    def _relative_file(self, filename: str) -> str:
        path = Path(filename)
        try:
            return str(path.resolve().relative_to(self.project_root))
        except ValueError:
            return str(path)

    def records(self) -> list[dict[str, object]]:
        threshold_seconds = max(0.0, self.config.threshold_ms / 1000.0)
        rows = [
            {
                "module": stat.module,
                "method": stat.method,
                "file": stat.file,
                "line": stat.line,
                "calls": stat.calls,
                "total_ms": round(stat.total_seconds * 1000, 2),
                "self_ms": round(stat.self_seconds * 1000, 2),
                "max_ms": round(stat.max_seconds * 1000, 2),
            }
            for stat in self._stats.values()
            if stat.total_seconds >= threshold_seconds
        ]
        rows.sort(key=lambda item: (float(item["total_ms"]), float(item["max_ms"])), reverse=True)
        return rows[: self.config.top_n]


def request_matches_method_timing(request: HttpRequest, config: MethodTimingConfig) -> bool:
    if any(request.path.startswith(prefix) for prefix in config.force_path_prefixes):
        return True
    return config.enabled and any(request.path.startswith(prefix) for prefix in config.path_prefixes)


class MethodTimingMiddleware:
    """请求级方法耗时埋点；只记录当前请求线程内的项目代码调用。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest):
        config = load_method_timing_config()
        if not request_matches_method_timing(request, config):
            return self.get_response(request)

        recorder = MethodTimingRecorder(config)
        started_at = time.perf_counter()
        recorder.start()
        try:
            return self.get_response(request)
        finally:
            recorder.stop()
            request_total_ms = round((time.perf_counter() - started_at) * 1000, 2)
            records = recorder.records()
            self._log_records(request, request_total_ms, records, config)

    def _log_records(
        self,
        request: HttpRequest,
        request_total_ms: float,
        records: list[dict[str, object]],
        config: MethodTimingConfig,
    ) -> None:
        log = bound_logger().bind(method_timings=records)
        log.info(
            "method_timing.summary method={} path={} request_total_ms={} shown={} threshold_ms={} top_n={}",
            request.method,
            request.path,
            request_total_ms,
            len(records),
            config.threshold_ms,
            config.top_n,
        )
        for rank, item in enumerate(records, start=1):
            log.info(
                "method_timing.item rank={} total_ms={} self_ms={} max_ms={} calls={} method={} file={}:{}",
                rank,
                item["total_ms"],
                item["self_ms"],
                item["max_ms"],
                item["calls"],
                item["module"] + "." + item["method"],
                _truncate(str(item["file"]), 256),
                item["line"],
            )
