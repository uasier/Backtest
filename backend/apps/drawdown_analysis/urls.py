from django.urls import path

from .views import (
    DrawdownAnalysisCoverageView,
    DrawdownAnalysisMarketDataPrepareView,
    DrawdownAnalysisMarketDataStatusView,
    DrawdownAnalysisRunView,
)

urlpatterns = [
    path(
        "market-data/prepare/",
        DrawdownAnalysisMarketDataPrepareView.as_view(),
        name="drawdown-analysis-market-data-prepare",
    ),
    path(
        "market-data/status/<str:symbol>/",
        DrawdownAnalysisMarketDataStatusView.as_view(),
        name="drawdown-analysis-market-data-status",
    ),
    path(
        "coverage/<str:symbol>/",
        DrawdownAnalysisCoverageView.as_view(),
        name="drawdown-analysis-coverage",
    ),
    path("run/", DrawdownAnalysisRunView.as_view(), name="drawdown-analysis-run"),
]
