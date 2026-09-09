"""Sync SSO settings to django-allauth SocialApp records."""

import os

from django.contrib.sites.models import Site

from core.models import SSOSettings


def bootstrap_sso_from_env():
    """Copy .env SSO values into the database on first use."""
    cfg = SSOSettings.load()
    changed = False
    if not cfg.microsoft_client_id and os.environ.get("MS_CLIENT_ID"):
        cfg.microsoft_client_id = os.environ.get("MS_CLIENT_ID", "")
        cfg.microsoft_client_secret = os.environ.get("MS_CLIENT_SECRET", "")
        cfg.microsoft_tenant_id = os.environ.get("MS_TENANT_ID", "common")
        cfg.microsoft_enabled = bool(cfg.microsoft_client_id)
        changed = True
    if not cfg.google_client_id and os.environ.get("GOOGLE_CLIENT_ID"):
        cfg.google_client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
        cfg.google_client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
        cfg.google_enabled = bool(cfg.google_client_id)
        changed = True
    if changed:
        cfg.save()
        sync_social_apps(cfg)
    return cfg


def sync_social_apps(cfg=None):
    """Write SocialApp rows from SSOSettings (database is source of truth)."""
    from allauth.socialaccount.models import SocialApp

    if cfg is None:
        cfg = SSOSettings.load()

    site = Site.objects.get_current()

    if cfg.microsoft_enabled and cfg.microsoft_client_id:
        app, _ = SocialApp.objects.update_or_create(
            provider="microsoft",
            defaults={
                "name": "Microsoft",
                "client_id": cfg.microsoft_client_id,
                "secret": cfg.microsoft_client_secret,
                "settings": {"tenant": cfg.microsoft_tenant_id or "common"},
            },
        )
        app.sites.set([site.pk])
    else:
        SocialApp.objects.filter(provider="microsoft").delete()

    if cfg.google_enabled and cfg.google_client_id:
        app, _ = SocialApp.objects.update_or_create(
            provider="google",
            defaults={
                "name": "Google",
                "client_id": cfg.google_client_id,
                "secret": cfg.google_client_secret,
                "settings": {},
            },
        )
        app.sites.set([site.pk])
    else:
        SocialApp.objects.filter(provider="google").delete()


def get_public_site_url(request):
    """Best-effort canonical site URL (HTTPS behind reverse proxy)."""
    from django.conf import settings

    configured = getattr(settings, "PUBLIC_SITE_URL", "")
    if configured:
        return configured.rstrip("/")

    host = request.get_host()
    if request.is_secure():
        scheme = "https"
    elif host.startswith(("localhost", "127.0.0.1")):
        scheme = "http"
    else:
        scheme = "https"
    return f"{scheme}://{host}"


def get_callback_urls(request):
    """Return redirect URIs to register in Azure / Google consoles."""
    base = f"{get_public_site_url(request)}/accounts"
    return {
        "microsoft": f"{base}/microsoft/login/callback/",
        "google": f"{base}/google/login/callback/",
    }
