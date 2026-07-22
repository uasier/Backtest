from rest_framework import serializers

from apps.accounts.models import User
from apps.permissions import services
from apps.permissions.models import PermissionItem, PermissionRole, PermissionSubjectAssignment


class PermissionRoleSerializer(serializers.ModelSerializer):
    permission_codes = serializers.SerializerMethodField()

    class Meta:
        model = PermissionRole
        fields = (
            "id",
            "code",
            "name",
            "description",
            "is_builtin",
            "enabled",
            "sort_order",
            "permission_codes",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "is_builtin", "permission_codes", "created_at", "updated_at")

    def get_permission_codes(self, obj: PermissionRole) -> list[str]:
        prefetched = getattr(obj, "prefetched_permission_codes", None)
        return prefetched if prefetched is not None else services.role_permission_codes(obj)

    def validate_code(self, value: str) -> str:
        normalized = value.strip().lower()
        if not normalized.replace("_", "").replace("-", "").isalnum():
            raise serializers.ValidationError("角色编码只能包含字母、数字、下划线或短横线")
        if self.instance and self.instance.is_builtin and normalized != self.instance.code:
            raise serializers.ValidationError("内置角色编码不能修改")
        return normalized


class PermissionSubjectAssignmentSerializer(serializers.ModelSerializer):
    permission_code = serializers.CharField(source="permission.code", read_only=True)

    class Meta:
        model = PermissionSubjectAssignment
        fields = (
            "id",
            "permission_code",
            "subject_type",
            "subject_key",
            "subject_name",
            "enabled",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class PermissionItemSerializer(serializers.ModelSerializer):
    subject_assignments = serializers.SerializerMethodField()

    class Meta:
        model = PermissionItem
        fields = (
            "id",
            "code",
            "name",
            "module",
            "resource",
            "action",
            "permission_type",
            "parent_code",
            "route_name",
            "page_path",
            "component_key",
            "ui_action_key",
            "api_method",
            "api_path",
            "subject_assignments",
            "description",
            "is_builtin",
            "enabled",
            "sort_order",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_subject_assignments(self, obj: PermissionItem) -> list[dict]:
        if self.context.get("include_subject_assignments") is False:
            return []
        assignments = getattr(obj, "prefetched_subject_assignments", None)
        if assignments is None:
            assignments = obj.subject_assignments.filter(enabled=True).order_by("subject_name", "subject_key")
        return PermissionSubjectAssignmentSerializer(assignments, many=True).data


class RolePermissionUpdateSerializer(serializers.Serializer):
    permission_codes = serializers.ListField(child=serializers.CharField(max_length=128), allow_empty=True)


class PermissionRoleUpdateSerializer(serializers.Serializer):
    role_codes = serializers.ListField(child=serializers.CharField(max_length=64), allow_empty=True)


class PermissionSubjectUpdateSerializer(serializers.Serializer):
    user_keys = serializers.ListField(
        child=serializers.CharField(max_length=150),
        allow_empty=True,
        required=False,
    )

    def validate_user_keys(self, value: list[str]) -> list[str]:
        usernames = list(dict.fromkeys(str(item or "").strip() for item in value if str(item or "").strip()))
        existing = set(User.objects.filter(username__in=usernames).values_list("username", flat=True))
        missing = [username for username in usernames if username not in existing]
        if missing:
            raise serializers.ValidationError(f"本地用户不存在：{', '.join(missing)}")
        return usernames


class UserRoleSaveSerializer(serializers.Serializer):
    role_codes = serializers.ListField(child=serializers.CharField(max_length=64), allow_empty=False)
