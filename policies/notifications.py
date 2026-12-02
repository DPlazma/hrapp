"""Policy email notifications — review due + acknowledgement chase-ups."""

import logging

from django.utils import timezone

from core.notification_rules import send_notification
from workflows.notifications import absolute_url, safe_notify, user_display, user_email

logger = logging.getLogger(__name__)


def notify_policy_review_due(policy, *, days_ahead=None):
    """Email all owners that a policy review is due / approaching."""
    owners = list(policy.owners.filter(is_active=True))
    review = policy.next_review_date
    today = timezone.localdate()
    if review and review < today:
        when = f"overdue since {review.strftime('%d %B %Y')}"
        subject = f"Policy review overdue — {policy.title}"
    elif review:
        when = f"due on {review.strftime('%d %B %Y')}"
        subject = f"Policy review due {review.strftime('%d %b %Y')} — {policy.title}"
    else:
        when = "due for review"
        subject = f"Policy review needed — {policy.title}"
    edit_url = absolute_url("policies:policy_edit", pk=policy.pk)
    body = (
        f"A policy you are responsible for needs review ({when}).\n\n"
        f"Policy: {policy.title}\n"
        f"Version: {policy.version}\n"
        f"Frequency: {policy.get_review_frequency_display()}\n"
        f"\nOpen in the HR Portal: {edit_url}\n"
    )
    fallback = [user_email(o) for o in owners if user_email(o)]
    ok, detail = send_notification(
        "policy_review_due",
        subject,
        body,
        context={"policy_owners": owners},
        fallback_emails=fallback,
        importance="high",
    )
    if ok:
        policy.review_last_reminded_at = timezone.now()
        policy.save(update_fields=["review_last_reminded_at"])
    return ok, detail


def notify_policy_ack_reminder(assignment, *, actor=None):
    """Remind one staff member about an outstanding policy acknowledgement."""
    user = assignment.user
    policy = assignment.policy
    read_url = absolute_url("policies:policy_read", pk=policy.pk)
    actor_bit = ""
    if actor:
        actor_bit = f"\nReminder sent by: {user_display(actor)}\n"
    subject = f"Reminder: please acknowledge — {policy.title}"
    body = (
        f"You still need to read and acknowledge a school policy.\n\n"
        f"Policy: {policy.title}\n"
        f"Version: {assignment.required_version}\n"
        f"{actor_bit}"
        f"\nOpen and acknowledge: {read_url}\n"
    )
    ok, detail = send_notification(
        "policy_ack_reminder",
        subject,
        body,
        context={"assignee": user},
        fallback_emails=user_email(user),
        importance="high",
    )
    if ok:
        assignment.ack_last_reminded_at = timezone.now()
        assignment.save(update_fields=["ack_last_reminded_at"])
    return ok, detail


def notify_policy_ack_digest(user, assignments):
    """One email listing several outstanding acknowledgements for a user."""
    if not assignments:
        return False, "Nothing outstanding"

    lines = []
    for assignment in assignments:
        url = absolute_url("policies:policy_read", pk=assignment.policy_id)
        lines.append(
            f"- {assignment.policy.title} (v{assignment.required_version}): {url}"
        )
    home_url = absolute_url("policies:home")
    body = (
        "You have outstanding policy acknowledgements in the HR Portal.\n\n"
        + "\n".join(lines)
        + f"\n\nView all: {home_url}\n"
    )
    subject = f"Reminder: {len(assignments)} polic{'ies' if len(assignments) != 1 else 'y'} to acknowledge"
    ok, detail = send_notification(
        "policy_ack_digest",
        subject,
        body,
        context={"assignee": user},
        fallback_emails=user_email(user),
        importance="high",
    )
    if ok:
        now = timezone.now()
        for assignment in assignments:
            assignment.ack_last_reminded_at = now
            assignment.save(update_fields=["ack_last_reminded_at"])
    return ok, detail


__all__ = [
    "notify_policy_review_due",
    "notify_policy_ack_reminder",
    "notify_policy_ack_digest",
    "safe_notify",
]
