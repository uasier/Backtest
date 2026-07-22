from django.db import models


class ApiAbnormalResponseLog(models.Model):
    """后端接口非正常响应记录，用于前端查询、定位和处理。"""

    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_RESOLVED = "resolved"
    STATUS_IGNORED = "ignored"
    HANDLE_STATUS_CHOICES = [
        (STATUS_PENDING, "待处理"),
        (STATUS_PROCESSING, "处理中"),
        (STATUS_RESOLVED, "已解决"),
        (STATUS_IGNORED, "已忽略"),
    ]

    request_id = models.CharField(max_length=128, db_index=True, verbose_name="请求 ID")
    trace_id = models.CharField(max_length=128, default="", blank=True, db_index=True, verbose_name="Trace ID")
    requested_at = models.DateTimeField(db_index=True, verbose_name="请求时间")

    requester_id = models.BigIntegerField(null=True, blank=True, db_index=True, verbose_name="请求人本地 ID")
    requester_username = models.CharField(max_length=150, default="", blank=True, db_index=True, verbose_name="请求人账号")
    requester_display = models.CharField(max_length=150, default="", blank=True, verbose_name="请求人展示名")

    method = models.CharField(max_length=16, db_index=True, verbose_name="HTTP 方法")
    path = models.CharField(max_length=512, db_index=True, verbose_name="接口路径")
    full_path = models.TextField(default="", blank=True, verbose_name="完整接口路径")
    query_string = models.TextField(default="", blank=True, verbose_name="查询参数字符串")
    query_params = models.JSONField(null=True, blank=True, verbose_name="查询参数")
    request_body = models.TextField(default="", blank=True, verbose_name="请求体")
    request_headers = models.JSONField(null=True, blank=True, verbose_name="请求头")
    request_files = models.JSONField(null=True, blank=True, verbose_name="上传文件元信息")
    view_name = models.CharField(max_length=256, default="", blank=True, db_index=True, verbose_name="视图名称")
    route = models.CharField(max_length=512, default="", blank=True, verbose_name="路由模板")

    status_code = models.IntegerField(db_index=True, verbose_name="响应 HTTP 状态码")
    response_content_type = models.CharField(max_length=128, default="", blank=True, verbose_name="响应类型")
    response_body = models.TextField(default="", blank=True, verbose_name="响应体")
    response_json = models.JSONField(null=True, blank=True, verbose_name="响应 JSON")
    response_length = models.IntegerField(default=0, verbose_name="响应长度")

    reason_types = models.CharField(max_length=256, default="", blank=True, db_index=True, verbose_name="异常类型摘要")
    reasons = models.JSONField(default=list, blank=True, verbose_name="异常原因")
    business_code = models.CharField(max_length=128, default="", blank=True, db_index=True, verbose_name="业务错误码")
    error_message = models.TextField(default="", blank=True, verbose_name="错误信息")

    client_ip = models.CharField(max_length=64, default="", blank=True, db_index=True, verbose_name="客户端 IP")
    user_agent = models.TextField(default="", blank=True, verbose_name="User-Agent")
    duration_ms = models.FloatField(default=0, db_index=True, verbose_name="请求耗时毫秒")

    handled_status = models.CharField(
        max_length=16,
        choices=HANDLE_STATUS_CHOICES,
        default=STATUS_PENDING,
        db_index=True,
        verbose_name="处理状态",
    )
    handled_note = models.TextField(default="", blank=True, verbose_name="处理备注")
    handled_by_id = models.BigIntegerField(null=True, blank=True, verbose_name="处理人本地 ID")
    handled_by_username = models.CharField(max_length=150, default="", blank=True, verbose_name="处理人账号")
    handled_at = models.DateTimeField(null=True, blank=True, verbose_name="处理时间")

    created_at = models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "api_abnormal_response_logs"
        ordering = ["-requested_at", "-id"]
        indexes = [
            models.Index(fields=["requested_at", "id"], name="abnormal_req_order_idx"),
            models.Index(fields=["handled_status", "requested_at", "id"], name="abnormal_handled_req_idx"),
            models.Index(fields=["status_code", "requested_at", "id"], name="abnormal_code_req_idx"),
            models.Index(fields=["method", "requested_at", "id"], name="abnormal_method_req_idx"),
            models.Index(fields=["requester_id", "requested_at", "id"], name="abnormal_user_req_idx"),
        ]
        verbose_name = "接口异常响应记录"
        verbose_name_plural = "接口异常响应记录"

    def __str__(self) -> str:
        return f"{self.method} {self.path} status={self.status_code} handled={self.handled_status}"
