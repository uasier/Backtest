"""将现有本地账号设置为 RBAC 超级管理员。"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.permissions import services as permission_services


class Command(BaseCommand):
    help = "将现有本地账号设置为 RBAC 超级管理员"

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True, help="现有本地账号用户名")

    @transaction.atomic
    def handle(self, *args, **options):
        username = str(options["username"] or "").strip()
        user = User.objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"本地账号不存在：{username}")
        permission_services.assign_roles_to_user(
            user=user,
            role_codes=[permission_services.ROLE_SUPER_ADMIN],
            operator=user,
        )
        if (
            not user.is_superuser
            or not user.is_staff
            or user.approval_status != User.ApprovalStatus.APPROVED
        ):
            user.is_superuser = True
            user.is_staff = True
            user.approval_status = User.ApprovalStatus.APPROVED
            user.reviewed_at = timezone.now()
            user.reviewed_by = user
            user.save(
                update_fields=[
                    "is_superuser",
                    "is_staff",
                    "approval_status",
                    "reviewed_at",
                    "reviewed_by",
                ]
            )
        self.stdout.write(self.style.SUCCESS(f"超管设置成功：username={username}"))
