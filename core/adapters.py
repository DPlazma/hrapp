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


class HRAppSocialAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        return True

    def pre_social_login(self, request, sociallogin):
        if sociallogin.is_existing:
            return
        arbor_id = _extract_arbor_staff_id(sociallogin.account.extra_data)
        if not arbor_id:
            return
        try:
            profile = StaffProfile.objects.select_related("user").get(
                arbor_staff_id=arbor_id
            )
        except StaffProfile.DoesNotExist:
            return
        sociallogin.connect(request, profile.user)

    def save_user(self, request, sociallogin, form=None):
        with transaction.atomic():
            user = super().save_user(request, sociallogin, form)
            arbor_id = _extract_arbor_staff_id(sociallogin.account.extra_data)
            defaults = {}
            if arbor_id:
                defaults["arbor_staff_id"] = arbor_id
            profile, _ = StaffProfile.objects.get_or_create(user=user, defaults=defaults)
            if arbor_id and profile.arbor_staff_id != arbor_id:
                profile.arbor_staff_id = arbor_id
                profile.save(update_fields=["arbor_staff_id"])
        return user
