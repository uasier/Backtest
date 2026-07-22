from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "apps.common"
    verbose_name = "Common"

    def ready(self) -> None:  # pragma: no cover
        # 兜底：即便 manage.py / wsgi 没显式 import logging_setup，
        # AppConfig.ready() 也会触发其模块级 configure()
        from . import logging_setup  # noqa: F401
