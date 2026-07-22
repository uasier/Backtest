from django.urls import path

from .views import (
    ApiAbnormalResponseHandleView,
    ApiAbnormalResponseLogDetailView,
    ApiAbnormalResponseLogListView,
    ApiAbnormalResponseStatsView,
)

urlpatterns = [
    path("", ApiAbnormalResponseLogListView.as_view(), name="api-abnormal-response-list"),
    path("stats", ApiAbnormalResponseStatsView.as_view(), name="api-abnormal-response-stats"),
    path("stats/", ApiAbnormalResponseStatsView.as_view()),
    path("<int:pk>", ApiAbnormalResponseLogDetailView.as_view(), name="api-abnormal-response-detail"),
    path("<int:pk>/", ApiAbnormalResponseLogDetailView.as_view()),
    path("<int:pk>/handle", ApiAbnormalResponseHandleView.as_view(), name="api-abnormal-response-handle"),
    path("<int:pk>/handle/", ApiAbnormalResponseHandleView.as_view()),
]
