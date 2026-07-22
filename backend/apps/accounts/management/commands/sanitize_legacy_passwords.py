"""扫描并禁用无法由 Django 识别的历史密码编码。"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.passwords import has_supported_password_encoding

User = get_user_model()
DEFAULT_BATCH_SIZE = 500
MAX_BATCH_SIZE = 5000


def _validate_batch_size(value) -> int:
    if isinstance(value, bool):
        raise CommandError(f"--batch-size 必须是 1 到 {MAX_BATCH_SIZE} 的整数")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise CommandError(f"--batch-size 必须是 1 到 {MAX_BATCH_SIZE} 的整数") from exc
    if not 1 <= parsed <= MAX_BATCH_SIZE:
        raise CommandError(f"--batch-size 必须是 1 到 {MAX_BATCH_SIZE} 的整数")
    return parsed


class Command(BaseCommand):
    help = "预览或禁用 accounts_user 中无法识别的历史密码"

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true", help="确认将异常密码设为 unusable")
        parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)

    def handle(self, *args, **options):
        batch_size = _validate_batch_size(options["batch_size"])
        queryset = User.objects.only("id", "password").order_by("id")
        count = sum(
            not has_supported_password_encoding(user.password)
            for user in queryset.iterator(chunk_size=batch_size)
        )
        self.stdout.write(f"历史密码扫描：users={queryset.count()} invalid={count}")
        if not options["confirm"]:
            self.stdout.write(self.style.WARNING("dry-run 完成，未修改任何账号"))
            return
        with transaction.atomic():
            rows = [user for user in queryset.select_for_update() if not has_supported_password_encoding(user.password)]
            for user in rows:
                user.set_unusable_password()
            User.objects.bulk_update(rows, ["password"])
        self.stdout.write(self.style.SUCCESS(f"历史密码处理完成：sanitized={len(rows)}"))
