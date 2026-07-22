from rest_framework import serializers

from .models import ApiAbnormalResponseLog


class ApiAbnormalResponseLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApiAbnormalResponseLog
        fields = [
            "id",
            "request_id",
            "trace_id",
            "requested_at",
            "requester_id",
            "requester_username",
            "requester_display",
            "method",
            "path",
            "full_path",
            "query_string",
            "query_params",
            "request_body",
            "request_headers",
            "request_files",
            "view_name",
            "route",
            "status_code",
            "response_content_type",
            "response_body",
            "response_json",
            "response_length",
            "reason_types",
            "reasons",
            "business_code",
            "error_message",
            "client_ip",
            "user_agent",
            "duration_ms",
            "handled_status",
            "handled_note",
            "handled_by_id",
            "handled_by_username",
            "handled_at",
            "created_at",
            "updated_at",
        ]


class ApiAbnormalResponseHandleSerializer(serializers.Serializer):
    handled_status = serializers.ChoiceField(choices=ApiAbnormalResponseLog.HANDLE_STATUS_CHOICES)
    handled_note = serializers.CharField(allow_blank=True, required=False)
