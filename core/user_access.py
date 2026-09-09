"""Helpers for the Users & access settings page."""

from core.adapters import _extract_arbor_staff_id
from workflows.workflow_schema import workflow_labels_for_user


def _link_status(arbor_staff_id, employee_id_raw, has_microsoft_sso):
    parsed = _extract_arbor_staff_id({"employeeId": employee_id_raw}) if employee_id_raw else None

    if has_microsoft_sso and employee_id_raw and parsed and arbor_staff_id == parsed:
        return "linked", "Linked — Entra and Arbor IDs match"
    if has_microsoft_sso and employee_id_raw and parsed and arbor_staff_id and arbor_staff_id != parsed:
        return "mismatch", f"Mismatch — Entra {employee_id_raw}, portal Arbor ID {arbor_staff_id}"
    if has_microsoft_sso and employee_id_raw and parsed and not arbor_staff_id:
        return "entra_only", f"Entra has {employee_id_raw} but no Arbor ID on profile yet"
    if has_microsoft_sso and not employee_id_raw:
        return "no_entra_id", "Microsoft sign-in linked but no employeeId returned"
    if arbor_staff_id and not has_microsoft_sso:
        return "arbor_only", f"Arbor ID {arbor_staff_id} set — no Microsoft sign-in yet"
    if arbor_staff_id:
        return "arbor_only", f"Arbor ID {arbor_staff_id} — waiting for Microsoft SSO link"
    if has_microsoft_sso:
        return "sso_only", "Microsoft sign-in only — no Arbor ID"
    return "local", "Local account (password or not yet linked)"


def build_user_access_rows(users):
    """Build display rows for users_access template."""
    from allauth.socialaccount.models import SocialAccount

    microsoft_accounts = {
        sa.user_id: sa
        for sa in SocialAccount.objects.filter(provider="microsoft").select_related("user")
    }

    rows = []
    for user in users:
        profile = getattr(user, "staffprofile", None)
        arbor_staff_id = profile.arbor_staff_id if profile else None
        social = microsoft_accounts.get(user.id)
        employee_id = ""
        if social and social.extra_data:
            employee_id = (
                social.extra_data.get("employeeId")
                or social.extra_data.get("employee_id")
                or social.extra_data.get("employeeID")
                or ""
            )

        status_key, status_label = _link_status(
            arbor_staff_id,
            employee_id,
            social is not None,
        )

        rows.append(
            {
                "user": user,
                "profile": profile,
                "arbor_staff_id": arbor_staff_id,
                "employee_id": employee_id,
                "has_microsoft_sso": social is not None,
                "microsoft_uid": social.uid if social else "",
                "workflow_roles": workflow_labels_for_user(user.id),
                "link_status": status_key,
                "link_label": status_label,
            }
        )

    return rows
