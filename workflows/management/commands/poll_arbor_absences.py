"""Poll Arbor for staff sickness absences and trigger RTW workflows."""

from datetime import datetime

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.arbor import get_arbor_client
from core.models import ArborSyncLog
from workflows.models import ArborAbsenceSnapshot, ReturnToWorkRecord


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

        created = updated = rtw_triggered = 0

        for absence in absences:
            arbor_id = str(absence.get("id", ""))
            if not arbor_id:
                continue

            staff = absence.get("staff") or {}
            category = (absence.get("staffAbsenceCategory") or {}).get("displayName", "")
            sickness = (absence.get("sicknessCategory") or {}).get("displayName", "")

            snapshot, was_created = ArborAbsenceSnapshot.objects.update_or_create(
                arbor_id=arbor_id,
                defaults={
                    "staff_arbor_id": str(staff.get("id", "")),
                    "staff_name": staff.get("displayName", ""),
                    "start_datetime": _parse_dt(absence.get("startDatetime")),
                    "end_datetime": _parse_dt(absence.get("endDatetime")),
                    "category": category,
                    "sickness_category": sickness,
                    "raw_data": absence,
                },
            )
            if was_created:
                created += 1
            else:
                updated += 1

            if snapshot.end_datetime and _is_sickness(category, sickness):
                rtw, rtw_created = ReturnToWorkRecord.objects.get_or_create(
                    absence_snapshot=snapshot,
                    defaults={"status": "pending_review"},
                )
                if rtw_created:
                    rtw_triggered += 1

        ArborSyncLog.objects.create(
            operation="poll_staff_absences",
            direction="read",
            attempted=len(absences),
            succeeded=len(absences),
            details={
                "created": created,
                "updated": updated,
                "rtw_triggered": rtw_triggered,
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Polled {len(absences)} absences — "
                f"{created} new, {updated} updated, {rtw_triggered} RTW triggered."
            )
        )


def _parse_dt(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if timezone.is_aware(value) else timezone.make_aware(value)
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if timezone.is_aware(dt) else timezone.make_aware(dt)
    except (TypeError, ValueError):
        return None


def _is_sickness(category, sickness):
    combined = f"{category} {sickness}".lower()
    return "sick" in combined or "illness" in combined
