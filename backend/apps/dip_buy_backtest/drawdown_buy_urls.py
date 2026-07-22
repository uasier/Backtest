from django.urls import path

from .views import (
    DrawdownBuyBacktestCoverageView,
    DrawdownBuyBacktestMarketDataPrepareView,
    DrawdownBuyBacktestMarketDataStatusView,
    DrawdownBuyBacktestRunView,
    DrawdownBuyBacktestShareCreateView,
)

urlpatterns = [
    path(
        "market-data/prepare/",
        DrawdownBuyBacktestMarketDataPrepareView.as_view(),
        name="drawdown-buy-market-data-prepare",
    ),
    path(
        "market-data/status/<str:symbol>/",
        DrawdownBuyBacktestMarketDataStatusView.as_view(),
        name="drawdown-buy-market-data-status",
    ),
    path(
        "coverage/<str:symbol>/",
        DrawdownBuyBacktestCoverageView.as_view(),
        name="drawdown-buy-coverage",
    ),
    path("run/", DrawdownBuyBacktestRunView.as_view(), name="drawdown-buy-run"),
    path(
        "shares/",
        DrawdownBuyBacktestShareCreateView.as_view(),
        name="drawdown-buy-share-create",
    ),
]
