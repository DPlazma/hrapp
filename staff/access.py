"""Feature switches for HR areas.

Portal admin (user.is_staff) is settings access only. Being named on a
workflow step is what fills Needs your attention. These switches grant
the extra area around that step.
"""


def _flag(user, name):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    profile = getattr(user, "staffprofile", None)
    return bool(profile and getattr(profile, name, False))


def can_manage_rtw(user):
    return _flag(user, "can_manage_rtw")


def can_manage_absence(user):
    return _flag(user, "can_manage_absence")


def can_manage_probation(user):
    return _flag(user, "can_manage_probation")


def can_view_staff_records(user):
    return _flag(user, "can_view_staff_records")


def can_view_staff_profiles(user):
    """Staff list, reports, and workflow cases."""
    return can_view_staff_records(user)


def can_open_staff_profile(user):
    """A single staff profile, including from an RTW or absence desk."""
    return (
        can_view_staff_records(user)
        or can_manage_rtw(user)
        or can_manage_absence(user)
    )
