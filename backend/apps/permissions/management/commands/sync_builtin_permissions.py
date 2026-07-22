from django.core.management.base import BaseCommand

from apps.permissions.services import ensure_builtin_permissions


class Command(BaseCommand):
    help = "同步内置 RBAC 角色和权限码"

    def handle(self, *args, **options):
        result = ensure_builtin_permissions(sync_defaults=True)
        self.stdout.write(
            self.style.SUCCESS(
                f"同步完成：roles={result['roles']} permissions={result['permissions']}"
            )
        )
