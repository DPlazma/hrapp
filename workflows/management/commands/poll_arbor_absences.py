"""Poll Arbor for staff sickness absences and trigger RTW workflows."""

from datetime import datetime

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.arbor import get_arbor_client
from core.models import ArborSyncLog
from staff.models import StaffProfile
from workflows.models import ArborAbsenceSnapshot, ReturnToWorkRecord
from workflows.notifications import notify_rtw_created, safe_notify
from workflows.rtw_policy import should_notify_rtw_created, should_trigger_rtw


def _decimal_or_none(value):
    from decimal import Decimal, InvalidOperation

    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


class Command(BaseCommand):
    help = "Poll Arbor for staff absences and create RTW records when sickness ends."

    def handle(self, *args, **options):
        client, err = get_arbor_client()
        if err:
            self.stderr.write(err)
            return

        try:
            absences = client.fetch_staff_absences()
        except Exception as exc:
            self.stderr.write(f"Failed to fetch absences: {exc}")
            return

        created = updated = rtw_triggered = linked = 0
        now = timezone.now()

        for absence in absences:
            arbor_id = str(absence.get("id", ""))
            if not arbor_id:
                continue

            staff = absence.get("staff") or {}
            category = (absence.get("staffAbsenceCategory") or {}).get("displayName", "")
            sickness = (absence.get("sicknessCategory") or {}).get("displayName", "")
            staff_arbor_id = str(staff.get("id", "") or "")
            working_days = _decimal_or_none(absence.get("workingDays"))
            if working_days is None:
                working_days = _decimal_or_none(absence.get("actualWorkingDays"))
            if working_days is None:
                working_days = _decimal_or_none(absence.get("calculatedWorkingDays"))
            working_hours = _decimal_or_none(absence.get("workingHours"))
            if working_hours is None:
                working_hours = _decimal_or_none(absence.get("actualWorkingHours"))
            if working_hours is None:
                working_hours = _decimal_or_none(absence.get("calculatedWorkingHours"))

            snapshot, was_created = ArborAbsenceSnapshot.objects.update_or_create(
                arbor_id=arbor_id,
                defaults={
                    "staff_arbor_id": staff_arbor_id,
                    "staff_name": staff.get("displayName", ""),
                    "start_datetime": _parse_dt(absence.get("startDatetime")),
                    "end_datetime": _parse_dt(absence.get("endDatetime")),
                    "category": category,
                    "sickness_category": sickness,
                    "working_days": working_days,
                    "working_hours": working_hours,
                    "raw_data": absence,
                },
            )
            if was_created:
                created += 1
            else:
                updated += 1

            if not should_trigger_rtw(snapshot, category, sickness, now):
                # Absence not ended, not sickness, or before this academic year.
                # Keep any existing pending RTW on file — UI hides it until
                # end_datetime is again in the past (Arbor extension case).
                continue

            staff_user = _resolve_staff_user(staff_arbor_id)
            rtw, rtw_created = ReturnToWorkRecord.objects.get_or_create(
                absence_snapshot=snapshot,
                defaults={
                    "status": "pending_staff",
                    "staff_user": staff_user,
                },
            )
            should_notify = False
            recent_enough = should_notify_rtw_created(snapshot, now)
            if rtw_created:
                rtw_triggered += 1
                should_notify = bool(staff_user) and recent_enough
            else:
                fields = []
                if not rtw.staff_user_id and staff_user:
                    rtw.staff_user = staff_user
                    fields.append("staff_user")
                    linked += 1
                    if rtw.status == "pending_staff" and recent_enough:
                        should_notify = True
                # Older pollers created RTW as pending_review with no form — send back to staff.
                if (
                    rtw.status == "pending_review"
                    and not rtw.form_submission_id
                ):
                    rtw.status = "pending_staff"
                    fields.append("status")
                    if recent_enough:
                        should_notify = bool(rtw.staff_user_id or staff_user)
                if fields:
                    rtw.save(update_fields=[*fields, "updated_at"])

            if should_notify:
                safe_notify(notify_rtw_created, rtw)
        ArborSyncLog.objects.create(
            operation="poll_staff_absences",
            direction="read",
            attempted=len(absences),
            succeeded=len(absences),
            details={
                "created": created,
                "updated": updated,
                "rtw_triggered": rtw_triggered,
                "staff_linked": linked,
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Polled {len(absences)} absences — "
                f"{created} new, {updated} updated, {rtw_triggered} RTW triggered"
                f"{f', {linked} staff linked' if linked else ''}."
            )
        )


def _parse_dt(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if timezone.is_aware(value) else timezone.make_aware(value)
    try:
        # Arbor often returns "YYYY-MM-DD HH:MM:SS" without timezone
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


def _resolve_staff_user(staff_arbor_id):
    if not staff_arbor_id:
        return None
    try:
        arbor_id = int(str(staff_arbor_id).strip())
    except (TypeError, ValueError):
        return None
    profile = (
        StaffProfile.objects.select_related("user")
        .filter(arbor_staff_id=arbor_id, user__is_active=True)
        .first()
    )
    return profile.user if profile else None
