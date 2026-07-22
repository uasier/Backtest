"""
请求级 trace_id 上下文。

WSGI 同步线程模型下，每个请求独占一个线程，ContextVar 天然隔离。
若未来切到 ASGI / 协程，需替换为 asgiref.local.Local 或为每次 await 显式传递。
"""
import uuid
from contextvars import ContextVar
from typing import Optional

from loguru import logger

_trace_id_var: ContextVar[Optional[str]] = ContextVar("trace_id", default=None)


def new_trace_id() -> str:
    """生成 32 位 hex（去掉 uuid 的连字符），便于在日志/响应头里阅读。"""
    return uuid.uuid4().hex


def set_trace_id(tid: str) -> None:
    _trace_id_var.set(tid)


def get_trace_id() -> Optional[str]:
    return _trace_id_var.get()


def reset_trace_id() -> None:
    _trace_id_var.set(None)


def bound_logger():
    """
    返回带 trace_id 的 loguru logger 实例。
    所有业务模块都应通过这个工厂取 logger，而不是直接 from loguru import logger，
    否则日志里的 trace_id 字段会缺失。
    """
    return logger.bind(trace_id=get_trace_id() or "-")
