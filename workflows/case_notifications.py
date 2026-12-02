"""Emails for generic workflow cases."""

import logging

from core.notification_rules import send_notification
from workflows.notifications import absolute_url, user_display

logger = logging.getLogger(__name__)


def notify_step_activated(case, step):
    subject_name = user_display(case.subject_user)
    link = absolute_url("workflows:case_detail", pk=case.pk)
    subject = f"Action needed: {step.label} — {subject_name}"
    body = (
        f"Hello {user_display(step.assignee)},\n\n"
        f"A workflow step is ready for you.\n\n"
        f"Staff member: {subject_name}\n"
        f"Step: {step.label}\n"
        f"Workflow: {case.workflow_key}\n\n"
        f"Open it here:\n{link}\n"
    )
    return send_notification(
        "workflow_step_activated",
        subject,
        body,
        context={"assignee": step.assignee, "subject": case.subject_user},
    )


def notify_step_reminder(case, step):
    subject_name = user_display(case.subject_user)
    link = absolute_url("workflows:case_detail", pk=case.pk)
    subject = f"Reminder: {step.label} — {subject_name}"
    body = (
        f"Hello {user_display(step.assignee)},\n\n"
        f"This is a reminder that a workflow step is still outstanding.\n\n"
        f"Staff member: {subject_name}\n"
        f"Step: {step.label}\n\n"
        f"Open it here:\n{link}\n"
    )
    return send_notification(
        "workflow_step_reminder",
        subject,
        body,
        context={"assignee": step.assignee, "subject": case.subject_user},
    )


def notify_hr_suggestion(suggestion):
    link = absolute_url("workflows:hr_inbox")
    subject = f"Possible probation: {user_display(suggestion.subject_user)}"
    body = (
        f"A new starter / contract may need a probation workflow.\n\n"
        f"Staff: {user_display(suggestion.subject_user)}\n"
        f"Suggested start: {suggestion.suggested_start_date or '—'}\n"
        f"Source: {suggestion.source}\n\n"
        f"Review in the HR inbox:\n{link}\n"
    )
    return send_notification(
        "probation_suggestion",
        subject,
        body,
        context={"subject": suggestion.subject_user},
    )
