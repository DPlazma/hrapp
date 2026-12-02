"""Helpers for writing planned absences back to Arbor."""

import re
from datetime import datetime

from django.utils import timezone

from core.arbor import get_arbor_client
from core.models import ArborSettings, ArborSyncLog
from staff.models import StaffProfile

# How Head can resolve an Arbor overlap when approving.
ARBOR_CONFLICT_ADD = "add"
ARBOR_CONFLICT_OVERWRITE = "overwrite"
ARBOR_CONFLICT_SKIP = "skip"
ARBOR_CONFLICT_MODES = {
    ARBOR_CONFLICT_ADD,
    ARBOR_CONFLICT_OVERWRITE,
    ARBOR_CONFLICT_SKIP,
}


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


def fetch_arbor_categories_for_ui():
    """Return (categories_list, error_message_or_None)."""
    client, err = get_arbor_client()
    if err:
        return [], err
    try:
        categories = client.fetch_staff_absence_categories() or []
    except Exception as exc:
        return [], str(exc)
    categories = sorted(
        categories,
        key=lambda c: (c.get("displayName") or "").lower(),
    )
    return categories, None


def default_arbor_category_id(req):
    """Prefer the category already chosen on the request, else Settings map."""
    if req.arbor_category_id:
        return str(req.arbor_category_id)
    cfg = ArborSettings.load()
    mapped = (cfg.absence_category_map or {}).get(req.absence_type)
    return str(mapped) if mapped else ""


def category_name_for_id(categories, category_id):
    cid = str(category_id or "")
    for cat in categories or []:
        if str(cat.get("id")) == cid:
            return (cat.get("displayName") or "").strip()
    return ""


def _parse_arbor_dt(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if timezone.is_aware(value) else timezone.make_aware(value)
    try:
        raw = str(value).strip().replace("Z", "+00:00")
        if "T" not in raw and " " in raw and "+" not in raw[-6:]:
            dt = datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S")
            return timezone.make_aware(dt, timezone.get_current_timezone())
        dt = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return None
    if timezone.is_naive(dt):
        return timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _intervals_overlap(a_start, a_end, b_start, b_end):
    if not a_start or not a_end or not b_start or not b_end:
        return False
    return a_start < b_end and a_end > b_start


def _tokenize(*parts):
    text = " ".join(str(p or "") for p in parts).lower()
    return {
        t
        for t in re.findall(r"[a-z0-9]{3,}", text)
        if t not in {"the", "and", "for", "with"}
    }


def _similarity_score(req, absence):
    """Higher = more likely the same emergency absence already on Arbor."""
    score = 0
    reasons = []
    cat = ((absence.get("staffAbsenceCategory") or {}).get("displayName") or "").strip()
    narrative = (absence.get("narrative") or "").strip()
    req_cat = (req.arbor_category_name or req.absence_type or "").strip()

    if cat and req_cat and cat.lower() == req_cat.lower():
        score += 40
        reasons.append("same category")
    elif cat and req_cat:
        shared = _tokenize(cat) & _tokenize(req_cat, req.absence_type)
        if shared:
            score += 15
            reasons.append("similar category")

    shared_words = _tokenize(narrative) & _tokenize(
        req.reason, req.bm_comments, req.absence_type
    )
    if shared_words:
        score += min(30, 10 * len(shared_words))
        reasons.append("similar wording")

    a_start = _parse_arbor_dt(absence.get("startDatetime"))
    a_end = _parse_arbor_dt(absence.get("endDatetime"))
    if a_start and a_end and req.start_date and req.end_date:
        if a_start.date() == req.start_date.date():
            score += 20
            reasons.append("same start day")
        start_delta = abs((a_start - req.start_date).total_seconds())
        end_delta = abs((a_end - req.end_date).total_seconds())
        if start_delta <= 3600 and end_delta <= 3600:
            score += 25
            reasons.append("similar times")

    if not reasons:
        reasons.append("time overlaps")
    return score, reasons


def find_overlapping_arbor_absences(req):
    """
    Live Arbor absences for this staff member that overlap the request window.

    Returns (overlaps: list[dict], error: str|None).
    """
    try:
        profile = StaffProfile.objects.get(user=req.requester)
    except StaffProfile.DoesNotExist:
        return [], "Staff profile not found for requester."
    if not profile.arbor_staff_id:
        return [], "Requester is not linked to an Arbor staff ID."

    client, err = get_arbor_client()
    if err:
        return [], err

    # Look a little before the request start so open-ended / early clocks still match.
    lookback_days = 14
    if req.start_date:
        delta = timezone.now() - req.start_date
        lookback_days = max(14, min(180, delta.days + 21))

    try:
        rows = client.fetch_absences_for_staff(
            profile.arbor_staff_id, since_days=lookback_days
        )
    except Exception as exc:
        return [], str(exc)

    overlaps = []
    for row in rows or []:
        a_start = _parse_arbor_dt(row.get("startDatetime"))
        a_end = _parse_arbor_dt(row.get("endDatetime"))
        if not _intervals_overlap(req.start_date, req.end_date, a_start, a_end):
            continue
        score, reasons = _similarity_score(req, row)
        cat = ((row.get("staffAbsenceCategory") or {}).get("displayName") or "").strip()
        overlaps.append(
            {
                "id": str(row.get("id") or ""),
                "start": a_start,
                "end": a_end,
                "category": cat,
                "narrative": (row.get("narrative") or "").strip(),
                "score": score,
                "reasons": reasons,
                "period_display": _period_label(a_start, a_end),
            }
        )
    overlaps.sort(key=lambda o: (-o["score"], o["start"] or timezone.now()))
    return overlaps, None


def _period_label(start, end):
    if not start or not end:
        return "—"
    if start.date() == end.date():
        return f"{start:%d %b %Y}, {start:%H:%M} – {end:%H:%M}"
    return f"{start:%d %b %Y %H:%M} – {end:%d %b %Y %H:%M}"


def _resolve_write_context(req):
    """Shared validation for create/update. Returns (ctx_dict, error)."""
    client, err = get_arbor_client()
    if err:
        return None, err

    try:
        profile = StaffProfile.objects.get(user=req.requester)
    except StaffProfile.DoesNotExist:
        return None, "Staff profile not found for requester."

    if not profile.arbor_staff_id:
        return None, "Requester is not linked to an Arbor staff ID."

    approver = req.reviewed_by_head
    if not approver:
        return None, "This request has no approver recorded, so Arbor Approved by cannot be set."
    try:
        approver_profile = StaffProfile.objects.get(user=approver)
    except StaffProfile.DoesNotExist:
        approver_profile = None
    if not approver_profile or not approver_profile.arbor_staff_id:
        name = approver.get_full_name() or approver.username
        return None, (
            f"{name} is not linked to an Arbor staff ID, "
            "so Approved by cannot be set."
        )

    category_id = (req.arbor_category_id or "").strip()
    if not category_id:
        cfg = ArborSettings.load()
        category_id = str((cfg.absence_category_map or {}).get(req.absence_type) or "")
    if not category_id:
        return None, (
            "No Arbor absence category selected. "
            "Choose one on the BM or Head review screen before approving."
        )

    narrative_parts = []
    if req.reason:
        narrative_parts.append(req.reason)
    if req.bm_comments:
        narrative_parts.append(f"BM: {req.bm_comments}")
    if req.head_comments:
        narrative_parts.append(f"Head: {req.head_comments}")
    if req.arbor_category_name:
        narrative_parts.append(f"Category: {req.arbor_category_name}")
    if req.cover_required is not None:
        narrative_parts.append(
            "Cover required" if req.cover_required else "Cover not required"
        )

    return {
        "client": client,
        "profile": profile,
        "approver_profile": approver_profile,
        "category_id": category_id,
        "narrative": "\n".join(narrative_parts),
    }, None


def _extract_arbor_id(result):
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
    return arbor_id


def write_planned_absence_to_arbor(
    req, *, conflict_mode=ARBOR_CONFLICT_ADD, existing_arbor_id=""
):
    """
    Push an approved PlannedAbsenceRequest to Arbor.

    conflict_mode:
      - add: create a new Arbor absence (default)
      - overwrite: update existing_arbor_id with this request's details
      - skip: do not write; optionally link to existing_arbor_id

    Returns (ok: bool, message: str).
    """
    mode = (conflict_mode or ARBOR_CONFLICT_ADD).strip()
    if mode not in ARBOR_CONFLICT_MODES:
        mode = ARBOR_CONFLICT_ADD
    existing_arbor_id = str(existing_arbor_id or "").strip()

    if mode == ARBOR_CONFLICT_SKIP:
        ArborSyncLog.objects.create(
            operation="push_planned_absence_skipped",
            direction="write",
            attempted=1,
            succeeded=1,
            failed=0,
            details={
                "request_id": req.pk,
                "existing_arbor_id": existing_arbor_id,
                "mode": mode,
            },
        )
        return True, existing_arbor_id or "skipped"

    ctx, err = _resolve_write_context(req)
    if err:
        return False, err

    client = ctx["client"]
    category_id = ctx["category_id"]
    narrative = ctx["narrative"]
    profile = ctx["profile"]
    approver_profile = ctx["approver_profile"]

    try:
        if mode == ARBOR_CONFLICT_OVERWRITE:
            if not existing_arbor_id:
                return False, "Choose which existing Arbor absence to update."
            fields = {
                "startDatetime": client.format_datetime(req.start_date),
                "endDatetime": client.format_datetime(req.end_date),
                "staffAbsenceCategory": {
                    "entityType": "StaffAbsenceCategory",
                    "href": client.category_href_for_id(category_id),
                },
                "narrative": narrative,
                "approvedByStaff": {
                    "entityType": "Staff",
                    "href": client.staff_href(approver_profile.arbor_staff_id),
                },
                "approvedDatetime": client.format_datetime(timezone.now()),
            }
            result = client.update_staff_absence(existing_arbor_id, fields)
            arbor_id = existing_arbor_id
            operation = "update_planned_absence"
        else:
            result = client.push_staff_absence(
                staff_href=client.staff_href(profile.arbor_staff_id),
                start_datetime=client.format_datetime(req.start_date),
                end_datetime=client.format_datetime(req.end_date),
                absence_category_href=client.category_href_for_id(category_id),
                narrative=narrative,
                approved_by_staff_href=client.staff_href(
                    approver_profile.arbor_staff_id
                ),
                approved_datetime=client.format_datetime(timezone.now()),
            )
            arbor_id = _extract_arbor_id(result)
            operation = "push_planned_absence"
    except Exception as exc:
        ArborSyncLog.objects.create(
            operation="push_planned_absence",
            direction="write",
            attempted=1,
            succeeded=0,
            failed=1,
            details={
                "request_id": req.pk,
                "error": str(exc),
                "mode": mode,
                "existing_arbor_id": existing_arbor_id,
            },
        )
        return False, str(exc)

    ArborSyncLog.objects.create(
        operation=operation,
        direction="write",
        attempted=1,
        succeeded=1,
        failed=0,
        details={
            "request_id": req.pk,
            "arbor_id": arbor_id,
            "category_id": category_id,
            "mode": mode,
            "existing_arbor_id": existing_arbor_id,
        },
    )
    if mode == ARBOR_CONFLICT_OVERWRITE:
        return True, arbor_id or existing_arbor_id
    return True, arbor_id or "Written to Arbor"
