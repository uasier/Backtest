from django.conf import settings
from django.db import models


class PermissionRole(models.Model):
    """RBAC 角色。"""

    code = models.CharField(max_length=64, unique=True, db_index=True, verbose_name="角色编码")
    name = models.CharField(max_length=128, verbose_name="角色名称")
    description = models.TextField(blank=True, default="", verbose_name="角色说明")
    is_builtin = models.BooleanField(default=False, verbose_name="是否内置")
    enabled = models.BooleanField(default=True, db_index=True, verbose_name="是否启用")
    sort_order = models.IntegerField(default=1000, verbose_name="排序")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "permission_roles"
        ordering = ["sort_order", "code"]
        verbose_name = "权限角色"
        verbose_name_plural = "权限角色"

    def __str__(self) -> str:
        return f"{self.name}({self.code})"


class PermissionItem(models.Model):
    """统一描述菜单、按钮、接口和数据权限。"""

    TYPE_MENU = "menu"
    TYPE_BUTTON = "button"
    TYPE_API = "api"
    TYPE_DATA = "data"
    TYPE_CHOICES = [
        (TYPE_MENU, "菜单"),
        (TYPE_BUTTON, "按钮"),
        (TYPE_API, "接口"),
        (TYPE_DATA, "数据"),
    ]

    code = models.CharField(max_length=128, unique=True, db_index=True, verbose_name="权限码")
    name = models.CharField(max_length=128, verbose_name="权限名称")
    module = models.CharField(max_length=64, db_index=True, verbose_name="模块")
    resource = models.CharField(max_length=64, blank=True, default="", verbose_name="资源")
    action = models.CharField(max_length=64, blank=True, default="", verbose_name="动作")
    permission_type = models.CharField(
        max_length=16,
        choices=TYPE_CHOICES,
        default=TYPE_BUTTON,
        db_index=True,
        verbose_name="权限类型",
    )
    parent_code = models.CharField(max_length=128, blank=True, default="", db_index=True, verbose_name="父权限码")
    route_name = models.CharField(max_length=128, blank=True, default="", verbose_name="前端路由名")
    page_path = models.CharField(max_length=256, blank=True, default="", verbose_name="页面路径")
    component_key = models.CharField(max_length=128, blank=True, default="", verbose_name="组件标识")
    ui_action_key = models.CharField(max_length=128, blank=True, default="", verbose_name="前端动作标识")
    api_method = models.CharField(max_length=16, blank=True, default="", verbose_name="接口方法")
    api_path = models.CharField(max_length=256, blank=True, default="", verbose_name="接口路径")
    description = models.TextField(blank=True, default="", verbose_name="说明")
    is_builtin = models.BooleanField(default=False, verbose_name="是否内置")
    enabled = models.BooleanField(default=True, db_index=True, verbose_name="是否启用")
    sort_order = models.IntegerField(default=1000, verbose_name="排序")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "permission_items"
        ordering = ["module", "sort_order", "code"]
        verbose_name = "权限点"
        verbose_name_plural = "权限点"

    def __str__(self) -> str:
        return f"{self.name}({self.code})"


class RolePermission(models.Model):
    role = models.ForeignKey(
        PermissionRole,
        on_delete=models.CASCADE,
        related_name="role_permissions",
        verbose_name="角色",
    )
    permission = models.ForeignKey(
        PermissionItem,
        on_delete=models.CASCADE,
        related_name="role_permissions",
        verbose_name="权限点",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="授权时间")

    class Meta:
        db_table = "role_permissions"
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="uniq_role_permission")]
        verbose_name = "角色权限"
        verbose_name_plural = "角色权限"


class PermissionSubjectAssignment(models.Model):
    """直接授予本地用户的权限点。"""

    TYPE_USER = "user"
    TYPE_CHOICES = [(TYPE_USER, "用户")]

    permission = models.ForeignKey(
        PermissionItem,
        on_delete=models.CASCADE,
        related_name="subject_assignments",
        verbose_name="权限点",
    )
    subject_type = models.CharField(
        max_length=16,
        choices=TYPE_CHOICES,
        default=TYPE_USER,
        db_index=True,
        verbose_name="授权对象类型",
    )
    subject_key = models.CharField(max_length=150, db_index=True, verbose_name="本地用户名")
    subject_name = models.CharField(max_length=256, blank=True, default="", verbose_name="用户显示名")
    enabled = models.BooleanField(default=True, db_index=True, verbose_name="是否启用")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_permission_subject_assignments",
        verbose_name="创建人",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_permission_subject_assignments",
        verbose_name="更新人",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "permission_subject_assignments"
        ordering = ["permission__module", "permission__sort_order", "subject_name", "subject_key"]
        constraints = [
            models.UniqueConstraint(
                fields=["permission", "subject_type", "subject_key"],
                name="uniq_permission_subject_assignment",
            )
        ]
        indexes = [
            models.Index(fields=["permission", "enabled"], name="psa_permission_enabled_idx"),
            models.Index(fields=["subject_type", "subject_key", "enabled"], name="psa_subject_enabled_idx"),
        ]
        verbose_name = "权限点直授权"
        verbose_name_plural = "权限点直授权"


class UserRoleAssignment(models.Model):
    """本地用户与 RBAC 角色的授权关系。"""

    SOURCE_MANUAL = "manual"
    SOURCE_MIGRATION = "migration"
    SOURCE_DEFAULT = "default"
    SOURCE_CHOICES = [
        (SOURCE_MANUAL, "手动配置"),
        (SOURCE_MIGRATION, "迁移导入"),
        (SOURCE_DEFAULT, "默认角色"),
    ]

    user_key = models.CharField(max_length=150, db_index=True, verbose_name="本地用户名")
    account_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="rbac_role_assignments",
        verbose_name="本地账号",
    )
    role = models.ForeignKey(
        PermissionRole,
        on_delete=models.CASCADE,
        related_name="user_assignments",
        verbose_name="角色",
    )
    source = models.CharField(max_length=16, choices=SOURCE_CHOICES, default=SOURCE_MANUAL, verbose_name="来源")
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="过期时间")
    enabled = models.BooleanField(default=True, db_index=True, verbose_name="是否启用")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_role_assignments",
        verbose_name="创建人",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_role_assignments",
        verbose_name="更新人",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "user_role_assignments"
        ordering = ["user_key", "role__sort_order", "role__code"]
        constraints = [
            models.UniqueConstraint(fields=["account_user", "role"], name="uniq_account_user_role")
        ]
        indexes = [
            models.Index(fields=["account_user", "enabled", "expires_at"], name="ura_account_enabled_idx"),
            models.Index(fields=["user_key", "enabled", "expires_at"], name="ura_user_enabled_idx"),
        ]
        verbose_name = "用户角色授权"
        verbose_name_plural = "用户角色授权"
