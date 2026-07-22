from django.urls import path

from .views import (
    KlineCoverageView,
    KlineRangeView,
    MarketDataExtractionCreateView,
    MarketDataExtractionStatusView,
)

urlpatterns = [
    path("extractions/", MarketDataExtractionCreateView.as_view(), name="kline-extraction-create"),
    path(
        "extractions/<str:symbol>/",
        MarketDataExtractionStatusView.as_view(),
        name="kline-extraction-status",
    ),
    path("<str:symbol>/coverage/", KlineCoverageView.as_view(), name="kline-coverage"),
    path("<str:symbol>/", KlineRangeView.as_view(), name="kline-range"),
]
