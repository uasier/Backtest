import importlib
import os
from pathlib import Path
from unittest import mock

from django.conf import settings as django_settings
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, SimpleTestCase, TestCase

from apps.common.models import ApiAbnormalResponseLog


class DefaultPortSettingsTest(SimpleTestCase):
    def _reload_settings(self):
        import config.settings

        return importlib.reload(config.settings)

    def test_frontend_default_port_and_cors_origin_are_40000(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {},
                clear=True,
            ),
        ):
            settings = self._reload_settings()
        self.assertEqual(settings.FRONTEND_PORT, "40000")
        self.assertIn("http://localhost:40000", settings.CORS_ALLOWED_ORIGINS)
        self.assertIn("http://127.0.0.1:40000", settings.CORS_ALLOWED_ORIGINS)

    def test_runserver_default_port_is_40001_and_can_be_overridden(self):
        import manage

        with mock.patch.dict(os.environ, {}, clear=True):
            default_argv = ["manage.py", "runserver"]
            manage._inject_runserver_port(default_argv)
        self.assertEqual(default_argv[2], "0.0.0.0:40001")

        with mock.patch.dict(os.environ, {"BACKEND_PORT": "41001"}, clear=True):
            custom_argv = ["manage.py", "runserver"]
            manage._inject_runserver_port(custom_argv)
        self.assertEqual(custom_argv[2], "0.0.0.0:41001")

    def test_invalid_runserver_port_falls_back_to_40001(self):
        import manage

        with mock.patch.dict(os.environ, {"BACKEND_PORT": "invalid"}, clear=True):
            argv = ["manage.py", "runserver"]
            manage._inject_runserver_port(argv)
        self.assertEqual(argv[2], "0.0.0.0:40001")


class CredentialSettingsTest(SimpleTestCase):
    def _reload_settings(self):
        import config.settings

        return importlib.reload(config.settings)

    def test_development_has_no_secret_fallback(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(os.environ, {}, clear=True),
        ):
            settings = self._reload_settings()
        self.assertEqual(settings.APP_ENV, "dev")
        self.assertEqual(settings.SECRET_KEY, "")

    def test_production_accepts_explicit_secret(self):
        secret = "production-test-secret-with-sufficient-length-and-variety-2026"
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {"APP_ENV": "prod", "DJANGO_SECRET_KEY": secret},
                clear=True,
            ),
        ):
            settings = self._reload_settings()
        self.assertEqual(settings.SECRET_KEY, secret)

    def test_production_rejects_missing_secret(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {"APP_ENV": "prod"},
                clear=True,
            ),
        ):
            with self.assertRaisesRegex(ImproperlyConfigured, "DJANGO_SECRET_KEY"):
                self._reload_settings()

    def test_production_rejects_placeholder_secret(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {"APP_ENV": "prod", "DJANGO_SECRET_KEY": "change-me-to-a-random-secret"},
                clear=True,
            ),
        ):
            with self.assertRaisesRegex(ImproperlyConfigured, "DJANGO_SECRET_KEY"):
                self._reload_settings()


class PasswordPolicySettingsTest(SimpleTestCase):
    def test_standard_password_validators_are_enabled(self):
        validators = {
            item["NAME"].rsplit(".", 1)[-1]: item for item in django_settings.AUTH_PASSWORD_VALIDATORS
        }
        self.assertEqual(
            set(validators),
            {
                "CommonPasswordValidator",
                "MinimumLengthValidator",
                "NumericPasswordValidator",
                "UserAttributeSimilarityValidator",
            },
        )
        self.assertEqual(validators["MinimumLengthValidator"]["OPTIONS"]["min_length"], 8)


class DatabaseSettingsTest(SimpleTestCase):
    def _reload_settings(self):
        import config.settings

        return importlib.reload(config.settings)

    def test_sqlite_is_default_database_backend(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(os.environ, {}, clear=True),
        ):
            settings = self._reload_settings()
        database = settings.DATABASES["default"]
        self.assertEqual(database["ENGINE"], "django.db.backends.sqlite3")
        self.assertTrue(str(database["NAME"]).endswith("backend/data/grid_backtest.sqlite3"))
        self.assertEqual(database["OPTIONS"]["timeout"], 20)

    def test_sqlite_path_can_be_overridden(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {"DATABASE_ENGINE": "sqlite", "SQLITE_NAME": "/tmp/custom.sqlite3"},
                clear=True,
            ),
        ):
            settings = self._reload_settings()
        self.assertEqual(settings.DATABASES["default"]["NAME"], "/tmp/custom.sqlite3")

    def test_sqlite_timeout_can_be_overridden_and_has_safe_fallback(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {"SQLITE_TIMEOUT_SECONDS": "45"},
                clear=True,
            ),
        ):
            settings = self._reload_settings()
        self.assertEqual(settings.DATABASES["default"]["OPTIONS"]["timeout"], 45)

        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {"SQLITE_TIMEOUT_SECONDS": "invalid"},
                clear=True,
            ),
        ):
            settings = self._reload_settings()
        self.assertEqual(settings.DATABASES["default"]["OPTIONS"]["timeout"], 20)

    def test_sqlite_timeout_is_at_least_one_second(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {"SQLITE_TIMEOUT_SECONDS": "0"},
                clear=True,
            ),
        ):
            settings = self._reload_settings()
        self.assertEqual(settings.DATABASES["default"]["OPTIONS"]["timeout"], 1)

    def test_mysql_can_be_selected_explicitly(self):
        env = {
            "DATABASE_ENGINE": "mysql",
            "MYSQL_DATABASE": "remote_db",
            "MYSQL_USER": "remote_user",
            "MYSQL_PASSWORD": "remote_password",
            "MYSQL_HOST": "10.0.0.8",
            "MYSQL_PORT": "3307",
        }
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(os.environ, env, clear=True),
        ):
            settings = self._reload_settings()
        database = settings.DATABASES["default"]
        self.assertEqual(database["ENGINE"], "django.db.backends.mysql")
        self.assertEqual(database["NAME"], "remote_db")
        self.assertEqual(database["HOST"], "10.0.0.8")

    def test_unknown_engine_is_rejected(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(
                os.environ,
                {"DATABASE_ENGINE": "unknown"},
                clear=True,
            ),
        ):
            with self.assertRaises(ImproperlyConfigured):
                self._reload_settings()


class CacheSettingsTest(SimpleTestCase):
    def _reload_settings(self):
        import config.settings

        return importlib.reload(config.settings)

    def test_default_cache_falls_back_to_locmem(self):
        with (
            mock.patch.object(Path, "exists", return_value=False),
            mock.patch.dict(os.environ, {}, clear=True),
        ):
            settings = self._reload_settings()
        cache = settings.CACHES[settings.APP_CACHE_ALIAS]
        self.assertEqual(cache["BACKEND"], "django.core.cache.backends.locmem.LocMemCache")


class HealthViewTest(TestCase):
    def test_health_endpoint_responds(self):
        response = Client().get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_readiness_endpoint_checks_database_and_cache(self):
        response = Client().get("/ready")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "checks": {"database": "ok", "cache": "ok"}},
        )

    def test_readiness_endpoint_returns_503_when_dependency_fails(self):
        with (
            mock.patch("config.health._database_ready", return_value=True),
            mock.patch("config.health._cache_ready", return_value=False),
        ):
            response = Client().get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "unavailable", "checks": {"database": "ok", "cache": "failed"}},
        )
        self.assertFalse(ApiAbnormalResponseLog.objects.exists())
