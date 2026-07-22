from django.apps import AppConfig


class BacktestSharesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.backtest_shares"
    verbose_name = "公开回测快照"
