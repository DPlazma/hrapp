"""Queries for policy review / acknowledgement reminders and compliance."""

from datetime import timedelta

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from policies.models import Policy, PolicyAcknowledgement, PolicyAssignment

# How far ahead of next_review_date to start emailing owners
DEFAULT_REVIEW_LEAD_DAYS = 30
# Don't re-email the same people more often than this
DEFAULT_COOLDOWN_DAYS = 7


def _cooldown_cutoff(days):
    return timezone.now() - timedelta(days=days)


def policies_needing_review_reminder(*, lead_days=DEFAULT_REVIEW_LEAD_DAYS, cooldown_days=DEFAULT_COOLDOWN_DAYS):
    """Published policies with a next review within lead_days (or overdue)."""
    today = timezone.localdate()
    horizon = today + timedelta(days=lead_days)
    cutoff = _cooldown_cutoff(cooldown_days)
    return (
        Policy.objects.filter(
            status=Policy.STATUS_PUBLISHED,
            next_review_date__isnull=False,
            next_review_date__lte=horizon,
        )
        .filter(
            Q(review_last_reminded_at__isnull=True)
            | Q(review_last_reminded_at__lt=cutoff)
        )
        .prefetch_related("owners")
        .order_by("next_review_date", "title")
    )


def outstanding_assignments(*, cooldown_days=None):
    """Assignments that still need acknowledgement for required_version."""
    acks = PolicyAcknowledgement.objects.filter(
        user_id=OuterRef("user_id"),
        policy_id=OuterRef("policy_id"),
        policy_version=OuterRef("required_version"),
    )
    qs = (
        PolicyAssignment.objects.filter(policy__status=Policy.STATUS_PUBLISHED)
        .annotate(is_complete=Exists(acks))
        .filter(is_complete=False)
        .select_related("policy", "user")
        .order_by("policy__title", "user__last_name", "user__first_name")
    )
    if cooldown_days is not None:
        cutoff = _cooldown_cutoff(cooldown_days)
        qs = qs.filter(
            Q(ack_last_reminded_at__isnull=True) | Q(ack_last_reminded_at__lt=cutoff)
        )
    return qs


def policies_review_status(*, lead_days=DEFAULT_REVIEW_LEAD_DAYS):
    """Split published policies into overdue / due soon / ok for compliance UI."""
    today = timezone.localdate()
    horizon = today + timedelta(days=lead_days)
    published = (
        Policy.objects.filter(status=Policy.STATUS_PUBLISHED)
        .prefetch_related("owners")
        .order_by("title")
    )
    overdue = []
    due_soon = []
    ok = []
    live = []
    for policy in published:
        if not policy.next_review_date:
            live.append(policy)
        elif policy.next_review_date < today:
            overdue.append(policy)
        elif policy.next_review_date <= horizon:
            due_soon.append(policy)
        else:
            ok.append(policy)
    overdue.sort(key=lambda p: p.next_review_date or today)
    due_soon.sort(key=lambda p: p.next_review_date or today)
    return {
        "overdue": overdue,
        "due_soon": due_soon,
        "ok": ok,
        "live": live,
        "lead_days": lead_days,
    }
