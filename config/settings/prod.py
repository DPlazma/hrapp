"""Production settings."""

import os

from .base import *  # noqa: F401, F403

DEBUG = False
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get(
        "DJANGO_ALLOWED_HOSTS",
        "localhost,127.0.0.1,hrapp,10.60.32.23",
    ).split(",")
    if h.strip()
]
CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if o.strip()
]

# Cloudflare tunnel terminates TLS; gunicorn sees HTTP.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"

# Canonical public URL (used for SSO redirect URI hints).
PUBLIC_SITE_URL = os.environ.get("DJANGO_PUBLIC_URL", "").rstrip("/")

# Email from DB settings applied at runtime via core.email backend hook
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
