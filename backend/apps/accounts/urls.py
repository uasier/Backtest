from django.urls import path

from .views import (
    BootstrapAdminView,
    ChangePasswordView,
    LoginView,
    LogoutView,
    ManagedUserApprovalView,
    ManagedUserDetailView,
    ManagedUserListView,
    ManagedUserPasswordResetView,
    MeView,
    RefreshView,
    RegisterView,
    SetupStatusView,
)

auth_patterns = [
    path("setup-status/", SetupStatusView.as_view(), name="auth-setup-status"),
    path("bootstrap-admin/", BootstrapAdminView.as_view(), name="auth-bootstrap-admin"),
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("me/", MeView.as_view(), name="auth-me"),
]

managed_user_patterns = [
    path("", ManagedUserListView.as_view(), name="managed-user-list"),
    path("<int:user_id>/", ManagedUserDetailView.as_view(), name="managed-user-detail"),
    path(
        "<int:user_id>/reset-password/",
        ManagedUserPasswordResetView.as_view(),
        name="managed-user-reset-password",
    ),
    path(
        "<int:user_id>/approval/",
        ManagedUserApprovalView.as_view(),
        name="managed-user-approval",
    ),
]

urlpatterns = auth_patterns
