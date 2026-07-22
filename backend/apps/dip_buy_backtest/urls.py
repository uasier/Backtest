from django.urls import path

from .views import (
    DipBuyBacktestCoverageView,
    DipBuyBacktestMarketDataPrepareView,
    DipBuyBacktestMarketDataStatusView,
    DipBuyBacktestRunView,
    DipBuyBacktestShareCreateView,
)

urlpatterns = [
    path(
        "market-data/prepare/",
        DipBuyBacktestMarketDataPrepareView.as_view(),
        name="dip-buy-market-data-prepare",
    ),
    path(
        "market-data/status/<str:symbol>/",
        DipBuyBacktestMarketDataStatusView.as_view(),
        name="dip-buy-market-data-status",
    ),
    path("coverage/<str:symbol>/", DipBuyBacktestCoverageView.as_view(), name="dip-buy-coverage"),
    path("run/", DipBuyBacktestRunView.as_view(), name="dip-buy-run"),
    path("shares/", DipBuyBacktestShareCreateView.as_view(), name="dip-buy-share-create"),
]
