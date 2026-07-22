from django.urls import path

from .views import (
    GridBacktestCoverageView,
    GridBacktestMarketDataPrepareView,
    GridBacktestMarketDataStatusView,
    GridBacktestRunView,
    GridBacktestShareCreateView,
)

urlpatterns = [
    path(
        "market-data/prepare/",
        GridBacktestMarketDataPrepareView.as_view(),
        name="grid-backtest-market-data-prepare",
    ),
    path(
        "market-data/status/<str:symbol>/",
        GridBacktestMarketDataStatusView.as_view(),
        name="grid-backtest-market-data-status",
    ),
    path("coverage/<str:symbol>/", GridBacktestCoverageView.as_view(), name="grid-backtest-coverage"),
    path("run/", GridBacktestRunView.as_view(), name="grid-backtest-run"),
    path("shares/", GridBacktestShareCreateView.as_view(), name="grid-backtest-share-create"),
]
