from django.urls import path

from policies import views

app_name = "policies"

urlpatterns = [
    path("", views.home, name="home"),
    path("read/<int:pk>/", views.policy_read, name="policy_read"),
    path(
        "read/<int:pk>/acknowledge/",
        views.policy_acknowledge,
        name="policy_acknowledge",
    ),
    path("library/", views.library, name="library"),
    path("library/new/", views.policy_new, name="policy_new"),
    path("library/<int:pk>/", views.policy_edit, name="policy_edit"),
    path("library/<int:pk>/preview/", views.policy_preview, name="policy_preview"),
    path("library/<int:pk>/assign/", views.policy_assign, name="policy_assign"),
    path("library/<int:pk>/delete/", views.policy_delete, name="policy_delete"),
    path("compliance/", views.compliance, name="compliance"),
    path("compliance/<int:pk>/", views.compliance_detail, name="compliance_detail"),
    path(
        "compliance/<int:pk>/remind-review/",
        views.remind_review,
        name="remind_review",
    ),
    path(
        "compliance/<int:pk>/remind/<int:user_id>/",
        views.remind_ack,
        name="remind_ack",
    ),
    path("templates/", views.template_list, name="template_list"),
    path("templates/new/", views.template_edit, name="template_new"),
    path("templates/<int:pk>/", views.template_edit, name="template_edit"),
    path("templates/<int:pk>/preview/", views.template_preview, name="template_preview"),
    path(
        "templates/<int:pk>/duplicate/",
        views.template_duplicate,
        name="template_duplicate",
    ),
]
