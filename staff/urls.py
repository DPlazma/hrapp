from django.urls import path

from . import views

app_name = "staff"

urlpatterns = [
    path("", views.staff_list, name="staff_list"),
    path("reports/", views.reports_dashboard, name="reports"),
    path("reports/staff/<int:user_id>/", views.staff_report, name="staff_report"),
    path("<int:user_id>/", views.staff_profile, name="staff_profile"),
    path("rtw/<int:pk>/print/", views.rtw_print, name="rtw_print"),
]
