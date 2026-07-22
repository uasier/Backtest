from django.contrib.auth.models import AbstractUser
from django.db import models


class AccountBootstrapState(models.Model):
    """为跨进程首管理员初始化提供稳定的数据库锁行。"""

    singleton_id = models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True)
    touched_at = models.DateTimeField(auto_now=True, verbose_name="最近初始化尝试时间")

    class Meta:
        db_table = "account_bootstrap_state"
        verbose_name = "账号初始化状态"


class User(AbstractUser):
    """使用用户名和密码认证的本地账号。"""

    class ApprovalStatus(models.TextChoices):
        PENDING = "pending", "待审批"
        APPROVED = "approved", "已批准"
        REJECTED = "rejected", "已拒绝"

    email = models.EmailField(blank=True, default="")
    role = models.CharField(max_length=64, default="member", verbose_name="主角色")
    approval_status = models.CharField(
        choices=ApprovalStatus.choices,
        db_index=True,
        default=ApprovalStatus.APPROVED,
        max_length=16,
        verbose_name="注册审批状态",
    )
    reviewed_at = models.DateTimeField(blank=True, null=True, verbose_name="审批时间")
    reviewed_by = models.ForeignKey(
        "self",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_accounts",
        verbose_name="审批人",
    )

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = []

    class Meta:
        db_table = "accounts_user"
        verbose_name = "用户"

    def __str__(self) -> str:
        return self.username
