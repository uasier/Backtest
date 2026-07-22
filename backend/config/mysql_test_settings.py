"""本地自动化测试设置：使用 MySQL 环境配置。"""

from .settings import *  # noqa: F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
