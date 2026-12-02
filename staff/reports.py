"""HR reports: school-wide glance metrics and per-staff sickness packs."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from staff.models import StaffProfile
from workflows.absence_stats import (
    _as_decimal,
    format_days_label,
    is_sickness_label,
    sickness_stats_for_staff,
)
from workflows.models import ArborAbsenceSnapshot, ReturnToWorkRecord


def lookback_window(months=12, as_of=None):
    as_of = as_of or timezone.now()
    since = as_of - timedelta(days=365 if months == 12 else int(months * 30.5))
    return since, as_of


def school_rtw_workload():
    """Open RTW counts for the reports dashboard."""
    return {
        "pending_staff": ReturnToWorkRecord.pending_staff_due().count(),
        "pending_review": ReturnToWorkRecord.objects.filter(
            status="pending_review"
        ).count(),
        "escalated": ReturnToWorkRecord.objects.filter(status="escalated").count(),
        "further_action": ReturnToWorkRecord.objects.filter(
            status="further_action"
        ).count(),
    }


def school_sickness_summary(months=12, top_n=10, as_of=None):
    """
    School-wide sickness totals and top absentees for the lookback window.

    Uses Arbor snapshots already synced by the poller.
    """
    since, as_of = lookback_window(months=months, as_of=as_of)
    qs = (
        ArborAbsenceSnapshot.objects.filter(
            start_datetime__gte=since,
            start_datetime__lte=as_of + timedelta(days=1),
        )
        .order_by("staff_arbor_id", "-start_datetime")
        .iterator(chunk_size=500)
    )

    total_count = 0
    total_days = Decimal("0")
    by_staff = defaultdict(
        lambda: {
            "staff_arbor_id": "",
            "staff_name": "",
            "absence_count": 0,
            "working_days": Decimal("0"),
        }
    )

    for snap in qs:
        if not is_sickness_label(snap.category, snap.sickness_category):
            continue
        total_count += 1
        days = _as_decimal(snap.working_days_value) or Decimal("0")
        total_days += days
        key = (snap.staff_arbor_id or "").strip() or f"name:{snap.staff_name}"
        row = by_staff[key]
        row["staff_arbor_id"] = (snap.staff_arbor_id or "").strip()
        row["staff_name"] = snap.staff_name or "Unknown"
        row["absence_count"] += 1
        row["working_days"] += days

    arbor_ids = [
        int(row["staff_arbor_id"])
        for row in by_staff.values()
        if row["staff_arbor_id"].isdigit()
    ]
    profile_by_arbor = {
        str(p.arbor_staff_id): p
        for p in StaffProfile.objects.filter(
            arbor_staff_id__in=arbor_ids
        ).select_related("user")
    }

    ranked = sorted(
        by_staff.values(),
        key=lambda r: (r["working_days"], r["absence_count"]),
        reverse=True,
    )
    top = []
    for row in ranked[:top_n]:
        profile = profile_by_arbor.get(row["staff_arbor_id"])
        top.append(
            {
                **row,
                "working_days_label": format_days_label(row["working_days"]),
                "user_id": profile.user_id if profile else None,
                "display_name": (
                    (profile.user.get_full_name() or profile.user.username)
                    if profile
                    else row["staff_name"]
                ),
            }
        )

    return {
        "lookback_months": months,
        "since": since,
        "as_of": as_of,
        "absence_count": total_count,
        "working_days": total_days,
        "working_days_label": format_days_label(total_days),
        "staff_with_sickness": len(by_staff),
        "top_absentees": top,
    }


def further_action_rtws(limit=15):
    """RTWs flagged for further action, newest first."""
    rows = []
    qs = (
        ReturnToWorkRecord.objects.filter(status="further_action")
        .select_related("absence_snapshot", "staff_user", "reviewed_by")
        .order_by("-reviewed_at", "-updated_at")[:limit]
    )
    for record in qs:
        snap = record.absence_snapshot
        if snap and snap.staff_name:
            staff_name = snap.staff_name
        elif record.staff_user_id:
            staff_name = (
                record.staff_user.get_full_name() or record.staff_user.username
            )
        else:
            staff_name = "Staff"
        rows.append(
            {
                "record": record,
                "staff_name": staff_name,
                "user_id": record.staff_user_id,
                "period": _period_label(snap),
                "category": snap.category_display if snap else "Return to work",
                "reviewed_at": record.reviewed_at,
            }
        )
    return rows


def _period_label(snap):
    if not snap:
        return ""
    start = snap.start_datetime.strftime("%d %b %Y") if snap.start_datetime else ""
    end = snap.end_datetime.strftime("%d %b %Y") if snap.end_datetime else ""
    return f"{start} – {end}".strip(" –")


def sickness_absences_for_staff(*, staff_user=None, staff_arbor_id=None, months=12):
    """Chronological sickness absences for one staff member."""
    from workflows.absence_stats import _resolve_arbor_ids

    arbor_ids = _resolve_arbor_ids(
        staff_arbor_id=staff_arbor_id, staff_user=staff_user
    )
    since, as_of = lookback_window(months=months)
    if not arbor_ids:
        return [], since, as_of

    snaps = [
        s
        for s in ArborAbsenceSnapshot.objects.filter(
            staff_arbor_id__in=arbor_ids,
            start_datetime__gte=since,
            start_datetime__lte=as_of + timedelta(days=1),
        ).order_by("-start_datetime")
        if is_sickness_label(s.category, s.sickness_category)
    ]
    return snaps, since, as_of


def staff_sickness_report(staff_user, months=12):
    """Full pack for the printable per-staff sickness report."""
    stats = sickness_stats_for_staff(staff_user=staff_user, months=months)
    absences, since, as_of = sickness_absences_for_staff(
        staff_user=staff_user, months=months
    )
    rtw_qs = list(
        ReturnToWorkRecord.objects.filter(staff_user=staff_user)
        .filter(
            absence_snapshot__start_datetime__gte=since,
            absence_snapshot__start_datetime__lte=as_of + timedelta(days=1),
        )
        .select_related("absence_snapshot", "reviewed_by")
        .order_by("-absence_snapshot__start_datetime")
    )
    extra = (
        ReturnToWorkRecord.objects.filter(staff_user=staff_user)
        .filter(absence_snapshot__start_datetime__isnull=True, created_at__gte=since)
        .select_related("absence_snapshot", "reviewed_by")
    )
    seen = {r.pk for r in rtw_qs}
    rtw_records = rtw_qs + [r for r in extra if r.pk not in seen]

    absence_rows = []
    for snap in absences:
        absence_rows.append(
            {
                "snap": snap,
                "period": _period_label(snap),
                "category": snap.category_display,
                "sickness_category": snap.sickness_category,
                "working_days_label": format_days_label(snap.working_days_value),
            }
        )

    return {
        "stats": stats,
        "working_days_label": format_days_label(stats["working_days"]),
        "since": since,
        "as_of": as_of,
        "months": months,
        "absences": absence_rows,
        "rtw_records": rtw_records,
    }
