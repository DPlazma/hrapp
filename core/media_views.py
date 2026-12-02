"""Serve uploaded media files in production (Django static() is DEBUG-only)."""

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.views.static import serve as static_serve


@login_required
def serve_media(request, path):
    """Authenticated access to MEDIA_ROOT uploads (e.g. policy logos)."""
    return static_serve(request, path, document_root=settings.MEDIA_ROOT)
