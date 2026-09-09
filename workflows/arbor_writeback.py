"""Helpers for writing planned absences back to Arbor."""

from datetime import datetime

from django.utils import timezone

from core.arbor import get_arbor_client
from core.models import ArborSettings, ArborSyncLog
from staff.models import StaffProfile


# Suggested default mappings from portal labels → Arbor category display names
DEFAULT_CATEGORY_NAME_HINTS = {
    "Annual leave": "Paid Holiday/Annual Leave",
    "Hospital Appointment": "Hospital Appointment",
    "Medical Appointment": "Medical Appointment",
    "Appointment": "Medical Appointment",
    "Compassionate leave": "Bereavement/Compassionate Leave",
    "Training / CPD": "Training",
    "Other": "Paid authorised absence",
}


def portal_absence_types():
    return [
        "Annual leave",
        "Hospital Appointment",
        "Medical Appointment",
        "Compassionate leave",
        "Training / CPD",
        "Other",
    ]


def suggest_category_map(arbor_categories):
    """Build a portal_type → category_id map using display-name hints."""
    by_name = {
        (c.get("displayName") or "").strip().lower(): str(c.get("id"))
        for c in arbor_categories
        if c.get("id") is not None
    }
    mapping = {}
    for portal_type, hint in DEFAULT_CATEGORY_NAME_HINTS.items():
        cid = by_name.get(hint.lower())
        if cid:
            mapping[portal_type] = cid
    return mapping


def parse_form_datetime(value):
    """Parse HTML datetime-local values into an aware datetime."""
    if not value:
        return None
    raw = value.strip().replace("Z", "")
    dt = None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            break
        except ValueError:
            continue
    if dt is None:
        raise ValueError(f"Invalid date/time: {value}")
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _to_arbor_iso(dt):
    if not dt:
        return None
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt.isoformat()


def write_planned_absence_to_arbor(req):
    """
    Push an approved PlannedAbsenceRequest to Arbor.
    Returns (ok: bool, message: str).
    """
    client, err = get_arbor_client()
    if err:
        return False, err

    try:
        profile = StaffProfile.objects.get(user=req.requester)
    except StaffProfile.DoesNotExist:
        return False, "Staff profile not found for requester."

    if not profile.arbor_staff_id:
        return False, "Requester is not linked to an Arbor staff ID."

    cfg = ArborSettings.load()
    category_id = (cfg.absence_category_map or {}).get(req.absence_type)
    if not category_id:
        return False, (
            f"No Arbor category mapped for “{req.absence_type}”. "
            "Set this under Settings → Arbor → Absence categories."
        )

    narrative_parts = []
    if req.reason:
        narrative_parts.append(req.reason)
    if req.bm_comments:
        narrative_parts.append(f"BM: {req.bm_comments}")
    if req.head_comments:
        narrative_parts.append(f"Head: {req.head_comments}")
    if req.payment_type:
        narrative_parts.append(f"Payment: {req.payment_type}")
    if req.cover_required is not None:
        narrative_parts.append(
            "Cover required" if req.cover_required else "Cover not required"
        )

    try:
        result = client.push_staff_absence(
            staff_href=client.staff_href(profile.arbor_staff_id),
            start_datetime=client.format_datetime(req.start_date),
            end_datetime=client.format_datetime(req.end_date),
            absence_category_href=client.category_href_for_id(category_id),
            narrative="\n".join(narrative_parts),
        )
    except Exception as exc:
        ArborSyncLog.objects.create(
            operation="push_planned_absence",
            direction="write",
            attempted=1,
            succeeded=0,
            failed=1,
            details={"request_id": req.pk, "error": str(exc)},
        )
        return False, str(exc)

    arbor_id = ""
    if isinstance(result, dict):
        absence = (
            result.get("staffAbsence")
            or (result.get("response") or {}).get("staffAbsence")
            or result
        )
        if isinstance(absence, dict):
            arbor_id = str(absence.get("id") or "")
            if not arbor_id:
                href = absence.get("href") or ""
                if href.rstrip("/").split("/"):
                    arbor_id = href.rstrip("/").split("/")[-1]

    ArborSyncLog.objects.create(
        operation="push_planned_absence",
        direction="write",
        attempted=1,
        succeeded=1,
        failed=0,
        details={
            "request_id": req.pk,
            "arbor_id": arbor_id,
            "category_id": category_id,
        },
    )
    return True, arbor_id or "Written to Arbor"
