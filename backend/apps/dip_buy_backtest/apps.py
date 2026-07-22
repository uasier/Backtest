from django.apps import AppConfig


class DipBuyBacktestConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.dip_buy_backtest"
    verbose_name = "下跌加仓回测"
