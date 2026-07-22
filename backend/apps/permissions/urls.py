from django.urls import path

from .views import (
    PermissionItemListView,
    PermissionItemRoleView,
    PermissionItemSubjectView,
    PermissionMatrixView,
    PermissionMeView,
    PermissionRoleDetailView,
    PermissionRoleListView,
    PermissionRolePermissionView,
    PermissionSubjectOptionListView,
    PermissionSyncView,
    UserRoleDetailView,
    UserRoleListView,
    UserRolePermissionView,
)

urlpatterns = [
    path("me/", PermissionMeView.as_view(), name="permission-me"),
    path("roles/", PermissionRoleListView.as_view(), name="permission-role-list"),
    path("roles/<int:role_id>/", PermissionRoleDetailView.as_view(), name="permission-role-detail"),
    path(
        "roles/<int:role_id>/permissions/",
        PermissionRolePermissionView.as_view(),
        name="permission-role-permissions",
    ),
    path("matrix/", PermissionMatrixView.as_view(), name="permission-matrix"),
    path("subjects/", PermissionSubjectOptionListView.as_view(), name="permission-subject-options"),
    path("items/", PermissionItemListView.as_view(), name="permission-item-list"),
    path("items/<str:permission_code>/roles/", PermissionItemRoleView.as_view(), name="permission-item-roles"),
    path("items/<str:permission_code>/subjects/", PermissionItemSubjectView.as_view(), name="permission-item-subjects"),
    path("items/sync/", PermissionSyncView.as_view(), name="permission-item-sync"),
    path("user-roles/", UserRoleListView.as_view(), name="permission-user-role-list"),
    path(
        "user-roles/<str:user_key>/permissions/",
        UserRolePermissionView.as_view(),
        name="permission-user-role-permissions",
    ),
    path("user-roles/<str:user_key>/", UserRoleDetailView.as_view(), name="permission-user-role-detail"),
]
