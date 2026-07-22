from django.urls import path

from .views import AccessCodesView, DictDetailView, DictListView, MenuAllView

urlpatterns = [
    path("menu/all", MenuAllView.as_view(), name="menu-all"),
    path("auth/access-codes/", AccessCodesView.as_view(), name="access-codes"),
    path("permissions/codes/", AccessCodesView.as_view(), name="permission-codes"),
    path("dicts/", DictListView.as_view(), name="dict-list"),
    path("dicts/<str:name>/", DictDetailView.as_view(), name="dict-detail"),
]
