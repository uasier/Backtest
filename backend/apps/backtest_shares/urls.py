from django.urls import path

from .views import PublicBacktestShareDetailView

urlpatterns = [
    path(
        "<uuid:token>/",
        PublicBacktestShareDetailView.as_view(),
        name="public-backtest-share-detail",
    ),
]
