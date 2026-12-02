"""URL configuration for HRapp."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path

from core.media_views import serve_media
from core.views import LocalLoginView

admin.site.site_header = "HR Portal Administration"
admin.site.site_title = "HR Portal"
admin.site.index_title = "Site Administration"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("locallogin/", LocalLoginView.as_view(), name="local_login"),
    path("accounts/", include("allauth.urls")),
    path("accounts/", include("django.contrib.auth.urls")),
    # Short shareable staff-form URLs (same views as /workflows/forms/)
    path("forms/", include(("workflows.staff_form_urls", "staff_forms"))),
    path("", include("core.urls")),
    path("workflows/", include("workflows.urls")),
    path("staff/", include("staff.urls")),
    path("policies/", include("policies.urls")),
    re_path(
        r"^media/(?P<path>.*)$",
        serve_media,
        name="serve_media",
    ),
]

if settings.DEBUG:
    # Prefer Django's helper in development; production uses serve_media above.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
