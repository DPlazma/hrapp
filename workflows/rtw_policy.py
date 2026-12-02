"""Shared rules for when return-to-work forms are opened and listed."""

from datetime import date

from workflows.absence_stats import is_sickness_label

# Fresh start for this portal — matches the Home chase-list cutoff.
# Historic pre-year absences stay in snapshots for stats but do not open RTWs.
RTW_ACADEMIC_YEAR_START = date(2026, 8, 22)

# Only email staff when the absence ended recently; older catch-up RTWs
# appear on the chase list for HR to remind manually.
RTW_NOTIFY_WITHIN_DAYS = 7


def should_trigger_rtw(snapshot, category="", sickness="", when=None):
    """
    Open an RTW when a sickness absence in this academic year has ended.

    Dismissed / completed records are handled by status later — this only
    decides whether a pending staff RTW should exist for the snapshot.
    """
    from django.utils import timezone

    when = when or timezone.now()
    if not snapshot.end_datetime or snapshot.end_datetime > when:
        return False
    if not snapshot.start_datetime:
        return False
    if snapshot.start_datetime.date() < RTW_ACADEMIC_YEAR_START:
        return False
    return is_sickness_label(category or snapshot.category, sickness or snapshot.sickness_category)


def should_notify_rtw_created(snapshot, when=None):
    from django.utils import timezone

    when = when or timezone.now()
    if not snapshot.end_datetime:
        return False
    age_days = (when - snapshot.end_datetime).days
    return age_days <= RTW_NOTIFY_WITHIN_DAYS
