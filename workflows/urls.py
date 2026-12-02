from django.urls import path

from . import case_views, staff_forms, views

app_name = "workflows"

urlpatterns = [
    path("forms/", staff_forms.staff_forms_list, name="staff_forms_list"),
    path("forms/<slug:key>/", staff_forms.staff_form_fill, name="staff_form_fill"),
    path("time-off/request/", views.request_time_off, name="request_time_off"),
    path("time-off/<int:pk>/", views.request_detail, name="request_detail"),
    path(
        "attachments/<int:pk>/download/",
        views.attachment_download,
        name="attachment_download",
    ),
    path("tasks/", views.my_tasks, name="my_tasks"),
    path("reviews/bm/", views.bm_review_list, name="bm_review_list"),
    path("reviews/bm/<int:pk>/", views.bm_review, name="bm_review"),
    path("reviews/head/", views.head_review_list, name="head_review_list"),
    path("reviews/head/<int:pk>/", views.head_review, name="head_review"),
    path("rtw/", views.rtw_review_list, name="rtw_review_list"),
    path("rtw/<int:pk>/", views.rtw_review, name="rtw_review"),
    path("rtw/<int:pk>/complete/", views.rtw_complete, name="rtw_complete"),
    path("rtw/<int:pk>/remind/", views.rtw_remind, name="rtw_remind"),
    path("rtw/<int:pk>/dismiss/", views.rtw_dismiss, name="rtw_dismiss"),
    path("rtw/bulk/", views.rtw_bulk, name="rtw_bulk"),
    path("rtw/dismiss/", views.rtw_dismiss_selected, name="rtw_dismiss_selected"),
    # Timed workflow cases (probation etc.)
    path("cases/", case_views.case_list, name="case_list"),
    path("cases/<int:pk>/", case_views.case_detail, name="case_detail"),
    path(
        "cases/<int:pk>/steps/<slug:step_id>/form/",
        case_views.case_complete_form,
        name="case_complete_form",
    ),
    path(
        "cases/<int:pk>/steps/<slug:step_id>/review/",
        case_views.case_complete_review,
        name="case_complete_review",
    ),
    path("cases/<int:pk>/cancel/", case_views.case_cancel, name="case_cancel"),
    path(
        "probation/start/<int:user_id>/",
        case_views.case_start_probation,
        name="case_start_probation",
    ),
    path("hr-inbox/", case_views.hr_inbox, name="hr_inbox"),
    path(
        "hr-inbox/<int:pk>/start/",
        case_views.hr_inbox_start,
        name="hr_inbox_start",
    ),
    path(
        "hr-inbox/<int:pk>/dismiss/",
        case_views.hr_inbox_dismiss,
        name="hr_inbox_dismiss",
    ),
]
