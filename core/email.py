"""Send email using SMTP settings stored in the database."""

import logging

from django.conf import settings
from django.core.mail import EmailMessage, get_connection

from core.models import EmailSettings

logger = logging.getLogger(__name__)


def is_email_enabled():
    cfg = EmailSettings.load()
    return bool(cfg.enabled and cfg.smtp_host and cfg.from_address)


def get_db_connection():
    cfg = EmailSettings.load()
    return get_connection(
        backend="django.core.mail.backends.smtp.EmailBackend",
        host=cfg.smtp_host,
        port=cfg.smtp_port,
        username=cfg.smtp_username or None,
        password=cfg.smtp_password or None,
        use_tls=cfg.smtp_use_tls,
    )


def send_portal_email(
    to_addrs,
    subject,
    body,
    *,
    cc_addrs=None,
    importance="normal",
    request_read_receipt=False,
):
    """
    Send a plain-text email. Returns (ok: bool, detail: str).
    Silently skips when email is disabled (not an error).
    """
    if isinstance(to_addrs, str):
        to_addrs = [to_addrs]
    to_addrs = [a.strip() for a in to_addrs if a and str(a).strip()]
    if not to_addrs:
        return False, "No recipient address"

    if not is_email_enabled():
        logger.info("Email skipped (disabled): %s", subject)
        return False, "Email notifications are disabled"

    cfg = EmailSettings.load()
    cc_addrs = [a.strip() for a in (cc_addrs or []) if a and str(a).strip()]

    headers = {}
    if importance == "high":
        headers["Importance"] = "high"
        headers["X-Priority"] = "1"
    elif importance == "low":
        headers["Importance"] = "low"
        headers["X-Priority"] = "5"
    if request_read_receipt and cfg.from_address:
        headers["Disposition-Notification-To"] = cfg.from_address

    try:
        msg = EmailMessage(
            subject=subject,
            body=body,
            from_email=cfg.from_address,
            to=to_addrs,
            cc=cc_addrs or None,
            connection=get_db_connection(),
            headers=headers or None,
        )
        msg.send(fail_silently=False)
        logger.info("Email sent to %s: %s", ", ".join(to_addrs), subject)
        return True, "sent"
    except Exception as exc:
        logger.exception("Email failed (%s): %s", subject, exc)
        return False, str(exc)


def send_test_email(to_addr):
    """Send a test message to verify SMTP settings."""
    site = getattr(settings, "PUBLIC_SITE_URL", "") or "the HR Portal"
    return send_portal_email(
        to_addr,
        "HR Portal — test email",
        (
            "This is a test message from the West Gate HR Portal.\n\n"
            f"If you received this, SMTP is configured correctly.\n\n"
            f"Site: {site}\n"
        ),
    )
