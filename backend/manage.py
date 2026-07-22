#!/usr/bin/env python
import os
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
OPTIONS_WITH_VALUES = {"--settings", "--pythonpath", "--verbosity", "-v"}


def _load_env_file(path: Path) -> None:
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


def _backend_port() -> str:
    port = os.getenv("BACKEND_PORT", "40001").strip()
    return port if port.isdigit() else "40001"


def _inject_runserver_port(argv: list[str]) -> None:
    if len(argv) < 2 or argv[1] != "runserver":
        return
    skip_next = False
    for arg in argv[2:]:
        if skip_next:
            skip_next = False
            continue
        if arg in OPTIONS_WITH_VALUES:
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        # 用户已经显式传入 addrport 时不覆盖。
        return
    argv.insert(2, f"0.0.0.0:{_backend_port()}")


def main():
    _load_env_file(PROJECT_DIR / ".env")
    _inject_runserver_port(sys.argv)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    # 在 Django 加载之前先初始化 loguru，确保 migrate / shell 等命令也走统一日志
    from apps.common import logging_setup  # noqa: F401

    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError("无法导入 Django，请确认虚拟环境已激活。") from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
