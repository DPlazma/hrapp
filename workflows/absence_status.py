"""Detect whether a staff member is currently away (for backup covering)."""

from __future__ import annotations

from django.db.models import Q
from django.utils import timezone

from workflows.absence_stats import _resolve_arbor_ids

# Per-request style cache: {(user_id, date_iso): bool}
_ABSENT_CACHE: dict[tuple[int, str], bool] = {}


def clear_absent_cache():
    _ABSENT_CACHE.clear()


def user_is_absent(user, when=None) -> bool:
    """
    True when this person appears to be away at ``when``.

    Sources (either is enough):
    - Arbor absence snapshot covering that moment
    - Portal planned absence already approved / synced / sync-failed
    """
    if not user or not getattr(user, "pk", None):
        return False
    when = when or timezone.now()
    cache_key = (user.pk, when.date().isoformat())
    if cache_key in _ABSENT_CACHE:
        return _ABSENT_CACHE[cache_key]

    absent = _arbor_absent(user, when) or _planned_absent(user, when)
    _ABSENT_CACHE[cache_key] = absent
    return absent


def _arbor_absent(user, when) -> bool:
    from workflows.models import ArborAbsenceSnapshot

    arbor_ids = _resolve_arbor_ids(staff_user=user)
    if not arbor_ids:
        return False
    return (
        ArborAbsenceSnapshot.objects.filter(
            staff_arbor_id__in=arbor_ids,
            start_datetime__lte=when,
        )
        .filter(Q(end_datetime__isnull=True) | Q(end_datetime__gte=when))
        .exists()
    )


def _planned_absent(user, when) -> bool:
    from workflows.models import PlannedAbsenceRequest

    return PlannedAbsenceRequest.objects.filter(
        requester=user,
        status__in={"approved", "synced", "sync_failed"},
        start_date__lte=when,
        end_date__gte=when,
    ).exists()


def pick_covering_user(primary, backup, when=None):
    """
    Prefer primary when present; promote backup only while primary is away.

    If primary is away and backup is also away (or missing), fall back to
    primary so work is not silently dropped.
    """
    when = when or timezone.now()
    if primary and primary.is_active and not user_is_absent(primary, when):
        return primary
    if backup and backup.is_active and not user_is_absent(backup, when):
        return backup
    if primary and primary.is_active:
        return primary
    if backup and backup.is_active:
        return backup
    return None


def covering_user_ids(primary_id, backup_id, when=None, exclude_user=None):
    """Return the single covering user id (list of 0–1 ids) for notify/tasks."""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    exclude_id = getattr(exclude_user, "pk", None)
    primary = None
    backup = None
    if primary_id and primary_id != exclude_id:
        primary = User.objects.filter(pk=primary_id, is_active=True).first()
    if backup_id and backup_id != exclude_id:
        backup = User.objects.filter(pk=backup_id, is_active=True).first()
    chosen = pick_covering_user(primary, backup, when=when)
    return [chosen.pk] if chosen else []
