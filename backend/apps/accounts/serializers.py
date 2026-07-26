from __future__ import annotations

from django.contrib.auth.validators import UnicodeUsernameValidator
from rest_framework import serializers

from apps.permissions import services as permission_services

from . import services
from .models import User
from .passwords import account_password_errors


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        user = services.login(attrs["username"], attrs["password"])
        if not user.is_active:
            raise serializers.ValidationError("账户已被禁用")
        if user.approval_status == User.ApprovalStatus.PENDING:
            raise serializers.ValidationError("账号待管理员审批")
        if user.approval_status == User.ApprovalStatus.REJECTED:
            raise serializers.ValidationError("注册申请已被拒绝")
        attrs["user"] = user
        return attrs


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        attrs["user"] = services.register(attrs["username"], attrs["password"])
        return attrs


class BootstrapAdminSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        attrs["user"] = services.bootstrap_initial_admin(attrs["username"], attrs["password"])
        return attrs


class RegistrationApprovalSerializer(serializers.Serializer):
    approval_status = serializers.ChoiceField(
        choices=(User.ApprovalStatus.APPROVED, User.ApprovalStatus.REJECTED)
    )


class ChangePasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)


class UserSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()
    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "display_name",
            "email",
            "is_active",
            "is_staff",
            "approval_status",
            "date_joined",
            "role",
            "roles",
        )
        read_only_fields = fields

    def get_display_name(self, obj: User) -> str:
        return obj.get_full_name() or obj.username

    def get_role(self, obj: User) -> str:
        if self.context.get("role_user_id") == obj.pk and self.context.get("role"):
            return self.context["role"]
        return services.effective_role(obj)

    def get_roles(self, obj: User) -> list[str]:
        if self.context.get("role_user_id") == obj.pk and "roles" in self.context:
            return list(self.context["roles"])
        return services.effective_roles(obj)


class ManagedUserSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    has_usable_password = serializers.SerializerMethodField()
    permission_subject_key = serializers.CharField(source="username", read_only=True)
    role = serializers.SerializerMethodField()
    roles = serializers.SerializerMethodField()
    reviewed_by_username = serializers.CharField(allow_null=True, source="reviewed_by.username", read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "display_name",
            "email",
            "is_active",
            "is_staff",
            "is_superuser",
            "approval_status",
            "reviewed_at",
            "reviewed_by_username",
            "date_joined",
            "last_login",
            "has_usable_password",
            "permission_subject_key",
            "role",
            "roles",
        )
        read_only_fields = fields

    def get_display_name(self, obj: User) -> str:
        return obj.get_full_name() or obj.username

    def get_has_usable_password(self, obj: User) -> bool:
        return obj.has_usable_password()

    def get_role(self, obj: User) -> str:
        return permission_services.effective_role(obj)

    def get_roles(self, obj: User) -> list[str]:
        return permission_services.get_user_role_codes(obj)


class ManagedUserUpsertSerializer(serializers.Serializer):
    """系统用户创建与更新入参。"""

    username = serializers.CharField(
        max_length=150,
        required=False,
        validators=[UnicodeUsernameValidator()],
    )
    password = serializers.CharField(
        allow_blank=True,
        max_length=128,
        required=False,
        trim_whitespace=False,
        write_only=True,
    )
    first_name = serializers.CharField(allow_blank=True, max_length=150, required=False)
    last_name = serializers.CharField(allow_blank=True, max_length=150, required=False)
    email = serializers.EmailField(allow_blank=True, required=False)
    is_active = serializers.BooleanField(required=False)
    is_staff = serializers.BooleanField(required=False)
    role_codes = serializers.ListField(
        allow_empty=True,
        child=serializers.CharField(max_length=64),
        required=False,
        write_only=True,
    )

    USER_FIELDS = (
        "username",
        "first_name",
        "last_name",
        "email",
        "is_active",
        "is_staff",
    )

    def validate(self, attrs):
        instance = self.instance
        username = str(attrs.get("username", getattr(instance, "username", "")) or "").strip()
        if instance is None and not username:
            raise serializers.ValidationError({"username": "用户名不能为空"})
        if username:
            queryset = User.objects.filter(username=username)
            if instance is not None:
                queryset = queryset.exclude(pk=instance.pk)
            if queryset.exists():
                raise serializers.ValidationError({"username": "用户名已存在"})
            attrs["username"] = username

        password = attrs.get("password")
        if instance is None and not password:
            raise serializers.ValidationError({"password": "创建用户时必须设置密码"})
        if password not in (None, ""):
            password_user = User(
                username=username,
                first_name=str(attrs.get("first_name", getattr(instance, "first_name", "")) or ""),
                last_name=str(attrs.get("last_name", getattr(instance, "last_name", "")) or ""),
                email=str(attrs.get("email", getattr(instance, "email", "")) or ""),
            )
            password_errors = account_password_errors(password, user=password_user)
            if password_errors:
                raise serializers.ValidationError({"password": password_errors})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        validated_data.pop("role_codes", None)
        user = User(**{field: validated_data[field] for field in self.USER_FIELDS if field in validated_data})
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", serializers.empty)
        validated_data.pop("role_codes", None)
        old_username = instance.username
        for field in self.USER_FIELDS:
            if field in validated_data:
                setattr(instance, field, validated_data[field])
        if password not in (serializers.empty, None, ""):
            instance.set_password(password)
        instance.save()
        if instance.username != old_username:
            # 延迟导入避免 accounts 与 permissions 模块的循环依赖。
            from apps.permissions import services as permission_services

            permission_services.rename_user_key(
                old_username=old_username,
                new_username=instance.username,
            )
        return instance


class MeUpdateSerializer(serializers.Serializer):
    """个人资料自助更新入参，仅允许有限字段并做类型与长度校验。"""

    first_name = serializers.CharField(allow_blank=True, max_length=150, required=False)
    last_name = serializers.CharField(allow_blank=True, max_length=150, required=False)
    email = serializers.EmailField(allow_blank=True, required=False)


class ManagedUserPasswordResetSerializer(serializers.Serializer):
    new_password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)

    def validate_new_password(self, value: str) -> str:
        password_errors = account_password_errors(value, user=self.context.get("user"))
        if password_errors:
            raise serializers.ValidationError(password_errors)
        return value
