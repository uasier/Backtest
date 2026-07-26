from django.urls import include, path

from apps.accounts.urls import auth_patterns, managed_user_patterns
from apps.accounts.views import ChangePasswordView, LoginView, LogoutView, RegisterView

from .health import liveness, readiness

_short_aliases = [
    ("login", LoginView),
    ("logout", LogoutView),
    ("register", RegisterView),
    ("change-password", ChangePasswordView),
]

urlpatterns = [
    path("health", liveness, name="health"),
    path("ready", readiness, name="ready"),
    path("api/auth/", include((auth_patterns, "auth"))),
    path("api/system/users/", include((managed_user_patterns, "system-users"))),
    path("api/permissions/", include("apps.permissions.urls")),
    path("api/kline/", include("apps.market_data.urls")),
    path("api/grid-backtests/", include("apps.grid_backtest.urls")),
    path("api/dip-buy-backtests/", include("apps.dip_buy_backtest.urls")),
    path("api/position-loss-backtests/", include("apps.dip_buy_backtest.position_loss_urls")),
    path("api/drawdown-buy-backtests/", include("apps.dip_buy_backtest.drawdown_buy_urls")),
    path("api/drawdown-analyses/", include("apps.drawdown_analysis.urls")),
    path("api/public/backtest-shares/", include("apps.backtest_shares.urls")),
    path("api/trading-fees/", include("apps.trading_fees.urls")),
    path("api/", include("apps.metadata.urls")),
]

for _name, _view in _short_aliases:
    urlpatterns += [
        path(f"api/{_name}", _view.as_view()),
        path(f"api/{_name}/", _view.as_view()),
    ]
