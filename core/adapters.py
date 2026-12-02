import re

from django.db import transaction

from allauth.socialaccount.adapter import DefaultSocialAccountAdapter

from staff.models import StaffProfile


def _extract_arbor_staff_id(extra_data):
    if not extra_data:
        return None
    raw = (
        extra_data.get("employeeId")
        or extra_data.get("employee_id")
        or extra_data.get("employeeID")
        or ""
    )
    if not raw:
        return None
    match = re.match(r"^\s*[Ss][Tt][Ff]_(\d+)\s*$", str(raw))
    if not match:
        return None
    try:
        return int(match.group(1))
    except (TypeError, ValueError):
        return None


def email_from_social_extra(extra_data):
    """Best email from Microsoft/Google socialaccount.extra_data."""
    if not extra_data:
        return None
    for key in ("mail", "email", "userPrincipalName", "preferred_username"):
        val = (extra_data.get(key) or "").strip()
        if val and "@" in val:
            return val
    return None


def sync_user_email_from_social(user, extra_data):
    """Fill blank User.email from SSO profile data."""
    if not user:
        return False
    if (user.email or "").strip():
        return False
    email = email_from_social_extra(extra_data)
    if not email:
        return False
    user.email = email
    user.save(update_fields=["email"])
    return True


class HRAppSocialAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        return True

    def pre_social_login(self, request, sociallogin):
        extra = sociallogin.account.extra_data or {}
        if sociallogin.is_existing:
            sync_user_email_from_social(sociallogin.user, extra)
            return

        arbor_id = _extract_arbor_staff_id(extra)
        if not arbor_id:
            return
        try:
            profile = StaffProfile.objects.select_related("user").get(
                arbor_staff_id=arbor_id
            )
        except StaffProfile.DoesNotExist:
            return
        sociallogin.connect(request, profile.user)
        sync_user_email_from_social(profile.user, extra)

    def save_user(self, request, sociallogin, form=None):
        with transaction.atomic():
            user = super().save_user(request, sociallogin, form)
            extra = sociallogin.account.extra_data or {}
            sync_user_email_from_social(user, extra)
            arbor_id = _extract_arbor_staff_id(extra)
            defaults = {}
            if arbor_id:
                defaults["arbor_staff_id"] = arbor_id
            profile, _ = StaffProfile.objects.get_or_create(user=user, defaults=defaults)
            if arbor_id and profile.arbor_staff_id != arbor_id:
                profile.arbor_staff_id = arbor_id
                profile.save(update_fields=["arbor_staff_id"])
        return user
