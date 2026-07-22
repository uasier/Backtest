"""
loguru 全局配置。

职责：
- 安装两个 sink：彩色 stdout（开发可读） + 滚动 JSON 文件（生产/ELK）
- 通过 InterceptHandler 把 stdlib logging 全部桥到 loguru，统一格式
- 幂等：autoreload 重新 import / gunicorn 多 worker 都不会重复挂 sink

入口约定：manage.py、config/wsgi.py 都在文件顶部 import 本模块（触发 configure()），
保证 management 命令、runserver、gunicorn 各种启动方式都生效，不只依赖 AppConfig.ready()。
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from loguru import logger

from apps.common.debug_logging import DEBUG_LOG_EXTRA_KEY, debug_logs_enabled, is_debug_log_record

_CONFIGURED = False
_TEST_COMMAND_NAMES = {"pytest", "py.test"}
_INFO_LEVEL_NO = logging.INFO

# stdout 人类可读格式（含 trace_id 字段，缺省时显示 "-"）
_STDOUT_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> "
    "<level>{level: <7}</level> "
    "<cyan>trace={extra[trace_id]}</cyan> "
    "<magenta>{name}:{function}:{line}</magenta> - "
    "<level>{message}</level>"
)


class InterceptHandler(logging.Handler):
    """把 stdlib logging 记录转发给 loguru，保持调用栈深度正确。"""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # 找到真实调用方的 frame，避免 loguru 把 logging 内部当成源位置
        frame, depth = sys._getframe(6), 6
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def _env_enabled(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default


def _env_str(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip()
    return normalized or default


def is_running_tests(argv: list[str] | None = None, environ: dict[str, str] | None = None) -> bool:
    """识别本地测试命令，用于隔离测试日志和性能埋点。"""
    argv = list(sys.argv if argv is None else argv)
    environ = os.environ if environ is None else environ
    command_names = {Path(item).name for item in argv}
    return (
        "test" in argv[1:]
        or bool(command_names & _TEST_COMMAND_NAMES)
        or str(environ.get("PYTEST_CURRENT_TEST") or "")
        or str(environ.get("DJANGO_TESTING") or "").strip().lower() in {"1", "true", "yes", "on"}
    )


def _default_stdout_level(testing: bool) -> str:
    if debug_logs_enabled(use_django_settings=False):
        return "DEBUG"
    return "WARNING" if testing else "INFO"


def _default_log_file_name(testing: bool) -> str:
    return "test.log" if testing else "app.log"


def _default_file_level() -> str:
    return "DEBUG" if debug_logs_enabled(use_django_settings=False) else "INFO"


def _default_stdout_enqueue(testing: bool) -> bool:
    return not testing and os.getenv("APP_ENV", "dev").strip().lower() == "prod"


def _log_record_filter(record: dict) -> bool:
    if debug_logs_enabled(use_django_settings=False):
        return True
    return record["level"].no >= _INFO_LEVEL_NO and not is_debug_log_record(record)


def configure(log_dir: str | None = None) -> None:
    """配置 loguru。多次调用是幂等的。"""
    global _CONFIGURED
    if _CONFIGURED:
        return

    testing = is_running_tests()
    log_dir = log_dir or os.getenv("LOG_DIR", "logs")
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    log_file = Path(log_dir) / _env_str("LOG_FILE", _default_log_file_name(testing))
    stdout_level = _env_str("LOG_LEVEL", _default_stdout_level(testing))
    stdout_enqueue = _env_enabled("LOG_STDOUT_ENQUEUE", _default_stdout_enqueue(testing))
    file_level = _env_str("LOG_FILE_LEVEL", stdout_level or _default_file_level())

    # 清掉 loguru 默认 sink，避免叠加
    logger.remove()

    # trace_id 默认值，避免 format 里 KeyError
    logger.configure(extra={"trace_id": "-"})

    logger.add(
        sys.stdout,
        format=_STDOUT_FORMAT,
        level=stdout_level,
        backtrace=False,
        diagnose=False,
        enqueue=stdout_enqueue,
        filter=_log_record_filter,
    )
    logger.add(
        str(log_file),
        rotation="00:00",        # 每天 0 点切
        retention="14 days",     # 保留 14 天
        compression="zip",
        serialize=True,          # 输出 JSON Lines
        level=file_level,
        backtrace=True,
        diagnose=False,
        enqueue=True,            # 多进程写文件安全
        filter=_log_record_filter,
    )

    # 把 stdlib logging（Django、urllib3、requests 等）整体桥到 loguru
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)
    for name in ("django", "django.server", "django.request", "urllib3", "requests"):
        std = logging.getLogger(name)
        std.handlers = [InterceptHandler()]
        std.propagate = False

    _CONFIGURED = True
    logger.bind(trace_id="-", **{DEBUG_LOG_EXTRA_KEY: True}).debug("loguru configured: stdout + {}", log_file)


# 模块级自动 configure：只要被 import 就生效
configure()
