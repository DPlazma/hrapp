"""Send policy review and acknowledgement reminder emails."""

from collections import defaultdict

from django.core.management.base import BaseCommand
from django.utils import timezone

from policies.notifications import (
    notify_policy_ack_digest,
    notify_policy_review_due,
    safe_notify,
)
from policies.reminders import (
    DEFAULT_COOLDOWN_DAYS,
    DEFAULT_REVIEW_LEAD_DAYS,
    outstanding_assignments,
    policies_needing_review_reminder,
)


class Command(BaseCommand):
    help = (
        "Email policy owners about approaching reviews, and staff about "
        "outstanding acknowledgements (with cooldown to avoid spam)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--lead-days",
            type=int,
            default=DEFAULT_REVIEW_LEAD_DAYS,
            help="Remind owners when next_review_date is within this many days (default 30).",
        )
        parser.add_argument(
            "--cooldown-days",
            type=int,
            default=DEFAULT_COOLDOWN_DAYS,
            help="Minimum days between repeat reminders (default 7).",
        )
        parser.add_argument(
            "--reviews-only",
            action="store_true",
            help="Only send review-due emails to owners.",
        )
        parser.add_argument(
            "--acks-only",
            action="store_true",
            help="Only send acknowledgement digests to staff.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List who would be emailed without sending.",
        )

    def handle(self, *args, **options):
        lead = options["lead_days"]
        cooldown = options["cooldown_days"]
        dry = options["dry_run"]
        do_reviews = not options["acks_only"]
        do_acks = not options["reviews_only"]

        review_sent = review_fail = 0
        ack_sent = ack_fail = 0

        if do_reviews:
            policies = list(
                policies_needing_review_reminder(
                    lead_days=lead, cooldown_days=cooldown
                )
            )
            self.stdout.write(
                f"Review reminders: {len(policies)} policy(ies) "
                f"(lead={lead}d, cooldown={cooldown}d)"
            )
            for policy in policies:
                owners = policy.owners.filter(is_active=True).count()
                if dry:
                    self.stdout.write(
                        f"  [dry-run] {policy.title} "
                        f"(review {policy.next_review_date}, {owners} owner(s))"
                    )
                    continue
                ok, detail = safe_notify(
                    notify_policy_review_due, policy, days_ahead=lead
                )
                if ok:
                    review_sent += 1
                    self.stdout.write(self.style.SUCCESS(f"  sent: {policy.title}"))
                else:
                    review_fail += 1
                    self.stdout.write(
                        self.style.WARNING(f"  skip/fail: {policy.title} — {detail}")
                    )

        if do_acks:
            rows = list(outstanding_assignments(cooldown_days=cooldown))
            by_user = defaultdict(list)
            for row in rows:
                by_user[row.user_id].append(row)
            self.stdout.write(
                f"Ack digests: {len(by_user)} staff, {len(rows)} outstanding "
                f"(cooldown={cooldown}d)"
            )
            for user_id, assignments in by_user.items():
                user = assignments[0].user
                if dry:
                    titles = ", ".join(a.policy.title for a in assignments)
                    self.stdout.write(
                        f"  [dry-run] {user.get_full_name() or user.username}: {titles}"
                    )
                    continue
                ok, detail = safe_notify(notify_policy_ack_digest, user, assignments)
                if ok:
                    ack_sent += 1
                    self.stdout.write(
                        self.style.SUCCESS(
                            f"  sent: {user.get_full_name() or user.username} "
                            f"({len(assignments)})"
                        )
                    )
                else:
                    ack_fail += 1
                    self.stdout.write(
                        self.style.WARNING(
                            f"  skip/fail: {user.get_full_name() or user.username} — {detail}"
                        )
                    )

        self.stdout.write(
            f"Done at {timezone.now().isoformat()} — "
            f"reviews {review_sent}/{review_sent + review_fail}, "
            f"ack digests {ack_sent}/{ack_sent + ack_fail}"
        )
