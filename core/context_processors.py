from core.models import PortalSettings


def portal_settings(request):
    portal = PortalSettings.load()
    show_staff_nav = False
    show_policies_nav = False
    is_policy_author = False
    if getattr(request, "user", None) and request.user.is_authenticated:
        from staff.access import can_view_staff_profiles
        from policies.access import can_author_policies, can_use_policies

        show_staff_nav = can_view_staff_profiles(request.user)
        show_policies_nav = can_use_policies(request.user)
        is_policy_author = can_author_policies(request.user)
    return {
        "portal_settings": portal,
        "office_phone": portal.office_phone,
        "show_staff_records_nav": show_staff_nav,
        "show_policies_nav": show_policies_nav,
        "is_policy_author": is_policy_author,
    }
