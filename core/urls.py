from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("settings/", views.settings_hub, name="settings_hub"),
    path("settings/arbor/", views.arbor_settings, name="arbor_settings"),
    path("settings/arbor/test/", views.arbor_test_connection, name="arbor_test_connection"),
    path(
        "settings/arbor/categories/",
        views.arbor_category_map,
        name="arbor_category_map",
    ),
    path("settings/arbor/import-staff/", views.arbor_import_staff, name="arbor_import_staff"),
    path("settings/email/", views.email_settings, name="email_settings"),
    path("settings/sso/", views.sso_settings, name="sso_settings"),
    path("settings/portal/", views.portal_settings_view, name="portal_settings"),
    path("settings/workflows/", views.workflow_editor_list, name="workflow_editor_list"),
    path(
        "settings/workflows/<slug:key>/",
        views.workflow_editor_edit,
        name="workflow_editor_edit",
    ),
    # Legacy redirect
    path("settings/roles/", views.workflow_editor_list, name="workflow_roles"),
    path("settings/users/", views.users_access, name="users_access"),
    path("settings/forms/", views.form_editor_list, name="form_editor_list"),
    path(
        "settings/forms/<str:workflow_type>/",
        views.form_editor_edit,
        name="form_editor_edit",
    ),
]
