"""Access helpers for the policies module."""

from django.contrib.auth import get_user_model


def can_author_policies(user):
    """Flagged policy authors can manage templates and the library."""
    if not user or not user.is_authenticated:
        return False
    profile = getattr(user, "staffprofile", None)
    return bool(profile and profile.is_policy_author)


def can_use_policies(user):
    """Any signed-in staff member can open Policies (read / acknowledge)."""
    return bool(user and user.is_authenticated and user.is_active)


def policy_author_candidates():
    """Active users who can author policies (for owner pickers)."""
    User = get_user_model()
    from staff.models import StaffProfile

    author_ids = StaffProfile.objects.filter(
        is_policy_author=True,
        user__is_active=True,
    ).values_list("user_id", flat=True)
    return list(
        User.objects.filter(id__in=author_ids, is_active=True).order_by(
            "last_name", "first_name", "username"
        )
    )


def user_owns_policy(user, policy):
    if not user or not user.is_authenticated:
        return False
    return policy.owners.filter(pk=user.pk).exists()
