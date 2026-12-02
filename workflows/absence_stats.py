"""Sickness absence stats from Arbor snapshots (working days, 12-month history)."""

from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from workflows.models import ArborAbsenceSnapshot


def is_sickness_label(category="", sickness=""):
    combined = f"{category or ''} {sickness or ''}".lower()
    return "sick" in combined or "illness" in combined


def _as_decimal(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def format_days(value):
    """Human-friendly day count, e.g. 1 → '1', 1.50 → '1.5'."""
    amount = _as_decimal(value)
    if amount is None:
        return None
    if amount == amount.to_integral_value():
        text = str(int(amount))
    else:
        text = format(amount.normalize(), "f").rstrip("0").rstrip(".")
    return text or "0"


def format_days_label(value):
    text = format_days(value)
    if text is None:
        return "—"
    unit = "day" if text == "1" else "days"
    return f"{text} {unit}"


def _resolve_arbor_ids(*, staff_arbor_id=None, staff_user=None):
    ids = set()
    if staff_arbor_id:
        ids.add(str(staff_arbor_id).strip())
    if staff_user is not None:
        profile = getattr(staff_user, "staff_profile", None)
        if profile is None:
            from staff.models import StaffProfile

            profile = (
                StaffProfile.objects.filter(user=staff_user)
                .only("arbor_staff_id")
                .first()
            )
        if profile and profile.arbor_staff_id:
            ids.add(str(profile.arbor_staff_id).strip())
    return {i for i in ids if i}


def sickness_stats_for_staff(
    *,
    staff_arbor_id=None,
    staff_user=None,
    exclude_arbor_id=None,
    months=12,
    as_of=None,
):
    """
    Return sickness absence counts and working days lost for the lookback window.

    ``previous_*`` excludes the current absence (useful for RTW “previous absences”
    questions). Totals include it when present in the window.
    """
    arbor_ids = _resolve_arbor_ids(
        staff_arbor_id=staff_arbor_id, staff_user=staff_user
    )
    empty = {
        "lookback_months": months,
        "absence_count": 0,
        "working_days": Decimal("0"),
        "previous_absence_count": 0,
        "previous_working_days": Decimal("0"),
        "has_arbor_link": bool(arbor_ids),
        "coverage_note": "",
        "since": None,
    }
    if not arbor_ids:
        return empty

    as_of = as_of or timezone.now()
    # Calendar-year lookback for “last 12 months”.
    since = as_of - timedelta(days=365 if months == 12 else int(months * 30.5))

    qs = ArborAbsenceSnapshot.objects.filter(
        staff_arbor_id__in=arbor_ids,
        start_datetime__gte=since,
        start_datetime__lte=as_of + timedelta(days=1),
    )
    snaps = [
        s
        for s in qs
        if is_sickness_label(s.category, s.sickness_category)
    ]

    def _days(snap):
        return _as_decimal(snap.working_days_value) or Decimal("0")

    total_days = sum((_days(s) for s in snaps), Decimal("0"))
    previous = [
        s
        for s in snaps
        if not exclude_arbor_id or str(s.arbor_id) != str(exclude_arbor_id)
    ]
    prev_days = sum((_days(s) for s in previous), Decimal("0"))

    oldest = min((s.start_datetime for s in snaps if s.start_datetime), default=None)
    coverage_note = ""
    if snaps and oldest and oldest > since + timedelta(days=14):
        coverage_note = (
            f"History available from {oldest.strftime('%-d %b %Y')} "
            "(older Arbor absences fill in as the poller catches up)."
        )
    elif not snaps:
        any_snap = ArborAbsenceSnapshot.objects.filter(
            staff_arbor_id__in=arbor_ids
        ).exists()
        if not any_snap:
            coverage_note = "No Arbor absences synced for this staff member yet."

    return {
        "lookback_months": months,
        "absence_count": len(snaps),
        "working_days": total_days,
        "previous_absence_count": len(previous),
        "previous_working_days": prev_days,
        "has_arbor_link": True,
        "coverage_note": coverage_note,
        "since": since,
    }


def absence_context_for_rtw(record):
    """Compact context for RTW review / staff overview cards."""
    snap = record.absence_snapshot if record.absence_snapshot_id else None
    staff_arbor_id = snap.staff_arbor_id if snap else ""
    stats = sickness_stats_for_staff(
        staff_arbor_id=staff_arbor_id,
        staff_user=record.staff_user,
        exclude_arbor_id=snap.arbor_id if snap else None,
        months=12,
    )
    this_days = snap.working_days_value if snap else None
    return {
        "this_working_days": this_days,
        "this_working_days_label": format_days_label(this_days),
        "stats": stats,
        "absence_count_12m": stats["absence_count"],
        "working_days_12m": stats["working_days"],
        "working_days_12m_label": format_days_label(stats["working_days"]),
        "previous_count_12m": stats["previous_absence_count"],
        "previous_days_12m_label": format_days_label(stats["previous_working_days"]),
        "coverage_note": stats["coverage_note"],
    }
