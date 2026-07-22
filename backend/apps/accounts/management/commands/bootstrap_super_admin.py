"""显式创建第一个本地 RBAC 超级管理员账号。"""

from django.core.management.base import BaseCommand, CommandError
from rest_framework import serializers

from apps.accounts import services


class Command(BaseCommand):
    help = "一次性创建首个本地 RBAC 超级管理员"

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True, help="本地用户名，3-20 位")
        parser.add_argument("--password", required=True, help="符合项目密码策略的初始密码")

    def handle(self, *args, **options):
        username = str(options["username"] or "").strip()
        password = str(options["password"] or "")
        try:
            services.bootstrap_initial_admin(username, password)
        except serializers.ValidationError as exc:
            raise CommandError(str(exc.detail)) from exc
        self.stdout.write(self.style.SUCCESS(f"首管理员创建成功：username={username}"))
