from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from workflows.case_notifications import notify_step_reminder
from workflows.engine import REMINDER_COOLDOWN, process_due_cases
from workflows.models import WorkflowCase, WorkflowStepInstance
from workflows.notifications import safe_notify


class Command(BaseCommand):
    help = "Advance due wait steps and send overdue reminders for workflow cases."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reminders-only",
            action="store_true",
            help="Only send overdue reminders; do not advance waits.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        advanced = 0
        if not options["reminders_only"]:
            advanced = process_due_cases(when=now)
            self.stdout.write(f"Advanced {advanced} waiting case(s).")

        reminded = 0
        overdue = WorkflowStepInstance.objects.filter(
            status=WorkflowStepInstance.STATUS_ACTIVE,
            case__status=WorkflowCase.STATUS_OPEN,
            due_at__isnull=False,
            due_at__lt=now,
            assignee__isnull=False,
        ).select_related("case", "case__subject_user", "assignee")
        for step in overdue:
            if step.last_reminded_at and (
                now - step.last_reminded_at
            ) < REMINDER_COOLDOWN:
                continue
            ok, _ = safe_notify(notify_step_reminder, step.case, step)
            if ok:
                step.last_reminded_at = now
                step.save(update_fields=["last_reminded_at"])
                reminded += 1
        self.stdout.write(f"Sent {reminded} reminder(s).")
