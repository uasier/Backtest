import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# 在 WSGI 拉起 Django 之前先初始化 loguru
from apps.common import logging_setup  # noqa: F401, E402

application = get_wsgi_application()
