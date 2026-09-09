from django.urls import path

from . import views

app_name = "workflows"

urlpatterns = [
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
]
