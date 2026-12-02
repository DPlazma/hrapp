"""Create HR inbox suggestions from Arbor staff contracts."""

from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.dateparse import parse_date

from core.arbor import get_arbor_client
from core.models import NotificationSettings
from core.notification_rules import is_notification_enabled
from staff.models import StaffProfile
from workflows.case_notifications import notify_hr_suggestion
from workflows.models import WorkflowCase, WorkflowStartSuggestion
from workflows.notifications import safe_notify


class Command(BaseCommand):
    help = (
        "Scan Arbor for future/new contract starts and queue HR inbox "
        "suggestions for probation (does not auto-start cases). "
        "Emails only if notification “probation_suggestion” is enabled."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--days-ahead",
            type=int,
            default=90,
            help="Include contract starts from the cutoff date up to this many days ahead.",
        )
        parser.add_argument(
            "--notify",
            action="store_true",
            help="Attempt email for newly created suggestions (still respects settings).",
        )

    def handle(self, *args, **options):
        today = date.today()
        cfg = NotificationSettings.load()
        if not cfg.probation_suggest_from:
            # First run: only look forward from today so we don't flood on existing staff
            cfg.probation_suggest_from = today
            cfg.save(update_fields=["probation_suggest_from", "updated_at"])
            self.stdout.write(
                f"Set probation_suggest_from={today.isoformat()} (first run)."
            )

        cutoff = cfg.probation_suggest_from
        window_end = today + timedelta(days=options["days_ahead"])

        past = WorkflowStartSuggestion.objects.filter(
            status=WorkflowStartSuggestion.STATUS_PENDING,
            suggested_start_date__lt=today,
        )
        dismissed = past.update(
            status=WorkflowStartSuggestion.STATUS_DISMISSED,
            resolved_at=timezone.now(),
            detail="Auto-dismissed: start date in the past",
        )
        undated = WorkflowStartSuggestion.objects.filter(
            status=WorkflowStartSuggestion.STATUS_PENDING,
            suggested_start_date__isnull=True,
        )
        dismissed += undated.update(
            status=WorkflowStartSuggestion.STATUS_DISMISSED,
            resolved_at=timezone.now(),
            detail="Auto-dismissed: missing start date",
        )
        if dismissed:
            self.stdout.write(f"Dismissed {dismissed} past/undated suggestion(s).")

        client, err = get_arbor_client()
        if err or not client:
            self.stderr.write(err or "Arbor not configured.")
            return

        profiles = {
            str(p.arbor_staff_id): p
            for p in StaffProfile.objects.filter(
                arbor_staff_id__isnull=False
            ).select_related("user")
        }
        if not profiles:
            self.stdout.write("No staff profiles linked to Arbor IDs.")
            return

        created = 0
        skipped = 0
        for arbor_id, profile in profiles.items():
            try:
                contract = client.fetch_active_staff_contract(arbor_id)
            except Exception as exc:
                self.stderr.write(f"Arbor error for staff {arbor_id}: {exc}")
                continue
            if not contract:
                continue
            start_raw = contract.get("startDate") or ""
            start = parse_date(str(start_raw)[:10]) if start_raw else None
            # Future starters only: on/after cutoff and on/after today
            if not start or start < cutoff or start < today or start > window_end:
                skipped += 1
                continue

            if WorkflowCase.objects.filter(
                workflow_key="probation",
                subject_user=profile.user,
                status=WorkflowCase.STATUS_OPEN,
            ).exists():
                skipped += 1
                continue

            source_ref = str(contract.get("id") or f"{arbor_id}:{start.isoformat()}")
            if WorkflowStartSuggestion.objects.filter(
                subject_user=profile.user,
                workflow_key="probation",
                source_ref=source_ref,
            ).exists():
                skipped += 1
                continue

            if WorkflowStartSuggestion.objects.filter(
                subject_user=profile.user,
                workflow_key="probation",
                status=WorkflowStartSuggestion.STATUS_PENDING,
            ).exists():
                skipped += 1
                continue

            suggestion = WorkflowStartSuggestion.objects.create(
                workflow_key="probation",
                subject_user=profile.user,
                suggested_start_date=start,
                source="arbor_contract",
                source_ref=source_ref,
                detail=f"Arbor contract start {start.isoformat()}",
            )
            if not profile.probation_start_date:
                profile.probation_start_date = start
                profile.save(update_fields=["probation_start_date"])
            created += 1
            if options["notify"] and is_notification_enabled("probation_suggestion"):
                safe_notify(notify_hr_suggestion, suggestion)

        self.stdout.write(
            f"Created {created} suggestion(s); skipped {skipped}. "
            f"Cutoff={cutoff.isoformat()} (emails only if notification enabled)."
        )
