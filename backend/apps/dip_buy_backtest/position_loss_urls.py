from django.urls import path

from .views import (
    PositionLossBacktestCoverageView,
    PositionLossBacktestMarketDataPrepareView,
    PositionLossBacktestMarketDataStatusView,
    PositionLossBacktestRunView,
    PositionLossBacktestShareCreateView,
)

urlpatterns = [
    path(
        "market-data/prepare/",
        PositionLossBacktestMarketDataPrepareView.as_view(),
        name="position-loss-market-data-prepare",
    ),
    path(
        "market-data/status/<str:symbol>/",
        PositionLossBacktestMarketDataStatusView.as_view(),
        name="position-loss-market-data-status",
    ),
    path(
        "coverage/<str:symbol>/",
        PositionLossBacktestCoverageView.as_view(),
        name="position-loss-coverage",
    ),
    path("run/", PositionLossBacktestRunView.as_view(), name="position-loss-run"),
    path(
        "shares/",
        PositionLossBacktestShareCreateView.as_view(),
        name="position-loss-share-create",
    ),
]
