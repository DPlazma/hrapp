from core.models import PortalSettings


def portal_settings(request):
    portal = PortalSettings.load()
    return {
        "portal_settings": portal,
        "office_phone": portal.office_phone,
    }
