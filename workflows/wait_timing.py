"""Wait-step duration helpers shared by the engine and builder."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from django.utils import timezone

from workflows.probation import add_months


def normalize_wait_config(step_def: dict, *, track_meta: dict | None = None) -> dict:
    """
    Return canonical wait fields: wait_amount, wait_unit, wait_from.

    Supports legacy wait_months / wait_months_key.
    """
    cfg = dict(step_def or {})
    amount = cfg.get("wait_amount", None)
    unit = (cfg.get("wait_unit") or "").strip()
    from_when = (cfg.get("wait_from") or "").strip()

    legacy_key = (cfg.get("wait_months_key") or "").strip()
    if legacy_key and track_meta and amount is None:
        amount = int(track_meta.get(legacy_key) or 0)
        unit = unit or "months"
        from_when = from_when or "case_start"
    elif cfg.get("wait_months") is not None and amount is None:
        amount = int(cfg["wait_months"])
        unit = unit or "months"
        from_when = from_when or "case_start"

    if amount is None:
        amount = 0
    if not unit:
        unit = "days"
    if not from_when:
        from_when = "previous_step"

    return {
        "wait_amount": int(amount),
        "wait_unit": unit,
        "wait_from": from_when,
    }


def add_wait_duration(base, amount: int, unit: str):
    """Add amount/unit to a date or datetime; returns aware datetime at start of day for date-like units."""
    amount = int(amount or 0)
    unit = (unit or "days").strip()
    tz = timezone.get_current_timezone()

    if isinstance(base, datetime):
        base_dt = base if timezone.is_aware(base) else timezone.make_aware(base, tz)
    elif isinstance(base, date):
        base_dt = timezone.make_aware(datetime.combine(base, time.min), tz)
    else:
        base_dt = timezone.now()

    if amount == 0:
        return base_dt

    if unit == "seconds":
        return base_dt + timedelta(seconds=amount)
    if unit == "minutes":
        return base_dt + timedelta(minutes=amount)
    if unit == "hours":
        return base_dt + timedelta(hours=amount)
    if unit == "days":
        return base_dt + timedelta(days=amount)
    if unit == "weeks":
        return base_dt + timedelta(weeks=amount)
    if unit == "months":
        return timezone.make_aware(
            datetime.combine(add_months(timezone.localdate(base_dt), amount), time.min),
            tz,
        )
    # Fallback
    return base_dt + timedelta(days=amount)


# Built-in probation start-form track still adjusts these step ids
PROBATION_WAIT_TRACK_MAP = {
    "wait_manager": "manager_months",
    "wait_leader": "leader_months",
    "wait_final": "final_months",
}
