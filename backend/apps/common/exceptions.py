from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

from apps.common.log_sanitization import safe_exception_frames
from apps.common.trace import bound_logger


def custom_exception_handler(exc, context):
    """统一错误响应格式：{"detail": "..."}；并把异常打到日志，带 trace_id。"""
    response = exception_handler(exc, context)
    request = context.get("request") if context else None
    path = getattr(request, "path", "-")
    method = getattr(request, "method", "-")

    if response is not None:
        # 异常对象的文本可能包含请求值；这里只记录类型，不把异常正文或 traceback 写入日志。
        log = bound_logger().bind(
            exception_frames=safe_exception_frames(exc),
            exception_type=type(exc).__name__,
        )
        emit = log.error if response.status_code >= 500 else log.warning
        emit(
            "api.exception method={} path={} status={} exc={}",
            method,
            path,
            response.status_code,
            type(exc).__name__,
        )
        return response

    # DRF 没识别 → 转 500，避免 Django 默认 500 页（HTML）破坏 JSON 协议
    bound_logger().bind(
        exception_frames=safe_exception_frames(exc),
        exception_type=type(exc).__name__,
    ).error(
        "api.exception.unhandled method={} path={} exc={}",
        method,
        path,
        type(exc).__name__,
    )
    # 兜底返回 500 时同样标记事务回滚，避免视图前半段写入被静默提交。
    set_rollback()
    return Response(
        {"detail": "internal server error"},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
