from django.urls import path

from .views import MyTradingFeeConfigView

urlpatterns = [
    path("me/", MyTradingFeeConfigView.as_view(), name="my-trading-fees"),
]
