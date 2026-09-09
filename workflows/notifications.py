"""Workflow email notifications — transactional + workflow-builder notify steps."""

import logging
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from core.email import send_portal_email
from workflows.workflow_schema import (
    find_step,
    get_workflow_steps,
    steps_between,
)

logger = logging.getLogger(__name__)
User = get_user_model()


def _site_base():
    return (getattr(settings, "PUBLIC_SITE_URL", "") or "").rstrip("/")


def absolute_url(path_name, **kwargs):
    path = reverse(path_name, kwargs=kwargs)
    base = _site_base()
    return f"{base}{path}" if base else path


def user_display(user):
    if not user:
        return "Staff member"
    return user.get_full_name() or user.username


def user_email(user):
    if not user:
        return None
    return (user.email or "").strip() or None


def emails_for_step(workflow_key, step_id):
    step = find_step_in_workflow(workflow_key, step_id)
    if not step:
        return []
    emails = []
    for uid in {step.get("assignee_user_id"), step.get("backup_user_id")}:
        if not uid:
            continue
        u = User.objects.filter(pk=uid, is_active=True).first()
        addr = user_email(u)
        if addr:
            emails.append(addr)
    return list(dict.fromkeys(emails))


def find_step_in_workflow(workflow_key, step_id):
    from workflows.models import WorkflowDefinition

    wf = WorkflowDefinition.get_active(workflow_key)
    step = find_step(wf, step_id) if wf else None
    if step:
        return step
    for s in get_workflow_steps(workflow_key):
        if s.get("id") == step_id:
            return s
    return None


def _planned_context(req, actor=None):
    return {
        "requester": user_display(req.requester),
        "requester_email": user_email(req.requester) or "",
        "period": req.period_display(),
        "absence_type": req.absence_type,
        "reason": req.reason or "",
        "status": req.get_status_display(),
        "request_url": absolute_url("workflows:request_detail", pk=req.pk),
        "tasks_url": absolute_url("workflows:my_tasks"),
        "actor": user_display(actor) if actor else "",
        "evidence_message": req.evidence_request_message or "",
    }


def _substitute(template, context):
    if not template:
        return ""
    text = template

    def repl(match):
        key = match.group(1).strip().lower()
        aliases = {
            "staff": "requester",
            "name": "requester",
            "when": "period",
            "type": "absence_type",
            "link": "request_url",
            "url": "request_url",
        }
        key = aliases.get(key, key)
        return str(context.get(key, match.group(0)))

    return re.sub(r"\{\{\s*([a-zA-Z_]+)\s*\}\}", repl, text)


def _send_to_users(addrs, subject, body, **kwargs):
    if not addrs:
        return
    send_portal_email(addrs, subject, body, **kwargs)


def run_notify_steps(workflow_key, from_step_id, until_step_id, context):
    """Send emails for notify-type steps between two workflow steps."""
    for step in steps_between(workflow_key, from_step_id, until_step_id):
        if step.get("type") != "notify":
            continue
        to_addrs = []
        mode = step.get("email_to_mode") or "requester"
        if mode == "requester":
            addr = context.get("requester_email")
            if addr:
                to_addrs.append(addr)
        elif mode == "user" and step.get("email_to_user_id"):
            u = User.objects.filter(pk=step["email_to_user_id"], is_active=True).first()
            addr = user_email(u)
            if addr:
                to_addrs.append(addr)

        cc_addrs = []
        if step.get("email_cc_user_id"):
            u = User.objects.filter(pk=step["email_cc_user_id"], is_active=True).first()
            addr = user_email(u)
            if addr:
                cc_addrs.append(addr)

        subject = _substitute(step.get("email_subject") or "HR Portal notification", context)
        body = _substitute(step.get("email_body") or "", context)
        if not body.strip():
            body = (
                f"{context.get('requester', 'A staff member')} — "
                f"{context.get('period', '')}\n\n"
                f"Open: {context.get('request_url', '')}\n"
            )

        _send_to_users(
            to_addrs,
            subject,
            body,
            cc_addrs=cc_addrs,
            importance=step.get("email_importance") or "normal",
            request_read_receipt=bool(step.get("email_request_read_receipt")),
        )


def notify_planned_absence_submitted(req):
    ctx = _planned_context(req)
    run_notify_steps("planned_absence", "staff_request", "bm_review", ctx)
    step = find_step_in_workflow("planned_absence", "bm_review")
    label = (step or {}).get("label") or "review"
    _send_to_users(
        emails_for_step("planned_absence", "bm_review"),
        f"Time off request — {user_display(req.requester)}",
        (
            f"A new time-off request needs your attention ({label}).\n\n"
            f"Staff: {ctx['requester']}\n"
            f"When: {ctx['period']}\n"
            f"Type: {ctx['absence_type']}\n"
            f"{('Reason: ' + ctx['reason'] + chr(10)) if ctx['reason'] else ''}"
            f"\nReview in My tasks: {ctx['tasks_url']}\n"
            f"View request: {ctx['request_url']}\n"
        ),
        importance="normal",
    )


def notify_planned_absence_forwarded(req, actor, from_step_id="bm_review", to_step_id="head_approval"):
    ctx = _planned_context(req, actor)
    run_notify_steps("planned_absence", from_step_id, to_step_id, ctx)
    step = find_step_in_workflow("planned_absence", to_step_id)
    label = (step or {}).get("label") or "the next reviewer"
    _send_to_users(
        emails_for_step("planned_absence", to_step_id),
        f"Time off request forwarded — {user_display(req.requester)}",
        (
            f"A time-off request has been forwarded to you ({label}).\n\n"
            f"Staff: {ctx['requester']}\n"
            f"When: {ctx['period']}\n"
            f"Type: {ctx['absence_type']}\n"
            f"Forwarded by: {ctx['actor']}\n"
            f"\nReview in My tasks: {ctx['tasks_url']}\n"
            f"View request: {ctx['request_url']}\n"
        ),
    )


def notify_planned_absence_evidence_requested(req, actor):
    ctx = _planned_context(req, actor)
    addr = user_email(req.requester)
    if not addr:
        return
    _send_to_users(
        addr,
        "Evidence needed on your time-off request",
        (
            f"Please upload evidence for your time-off request.\n\n"
            f"When: {ctx['period']}\n"
            f"Type: {ctx['absence_type']}\n"
            f"\nWhat we need:\n{ctx['evidence_message']}\n"
            f"\nUpload here: {ctx['request_url']}\n"
        ),
        importance="high",
    )


def notify_planned_absence_evidence_submitted(req):
    ctx = _planned_context(req)
    step_id = "bm_review" if req.evidence_resume_status == "with_bm" else "head_approval"
    step = find_step_in_workflow("planned_absence", step_id)
    label = (step or {}).get("label") or "reviewer"
    _send_to_users(
        emails_for_step("planned_absence", step_id),
        f"Evidence uploaded — {user_display(req.requester)}",
        (
            f"{ctx['requester']} has uploaded evidence for their time-off request.\n\n"
            f"When: {ctx['period']}\n"
            f"Type: {ctx['absence_type']}\n"
            f"\nContinue review ({label}): {ctx['tasks_url']}\n"
            f"View request: {ctx['request_url']}\n"
        ),
    )


def notify_planned_absence_declined(req, actor, step_id):
    ctx = _planned_context(req, actor)
    addr = user_email(req.requester)
    if not addr:
        return
    step = find_step_in_workflow("planned_absence", step_id)
    label = (step or {}).get("label") or "Reviewer"
    _send_to_users(
        addr,
        "Your time-off request was declined",
        (
            f"Your time-off request was declined by {label}.\n\n"
            f"When: {ctx['period']}\n"
            f"Type: {ctx['absence_type']}\n"
            f"Declined by: {ctx['actor']}\n"
            f"\nView details: {ctx['request_url']}\n"
        ),
    )


def notify_planned_absence_approved(req, actor):
    ctx = _planned_context(req, actor)
    run_notify_steps("planned_absence", "head_approval", "write_arbor", ctx)
    addr = user_email(req.requester)
    if not addr:
        return
    _send_to_users(
        addr,
        "Your time-off request was approved",
        (
            f"Your time-off request has been approved"
            f"{' and sent to Arbor' if req.status == 'synced' else ''}.\n\n"
            f"When: {ctx['period']}\n"
            f"Type: {ctx['absence_type']}\n"
            f"\nView details: {ctx['request_url']}\n"
        ),
    )


def notify_rtw_escalated(record, actor):
    staff_name = (
        record.absence_snapshot.staff_name
        if record.absence_snapshot_id
        else user_display(record.staff_user)
    )
    ctx = {
        "requester": staff_name,
        "requester_email": user_email(record.staff_user) or "",
        "period": "",
        "absence_type": record.absence_snapshot.category if record.absence_snapshot_id else "Return to work",
        "reason": record.escalation_reason or "",
        "status": record.get_status_display(),
        "request_url": absolute_url("workflows:rtw_review", pk=record.pk),
        "tasks_url": absolute_url("workflows:my_tasks"),
        "actor": user_display(actor),
        "evidence_message": "",
    }
    if record.absence_snapshot_id:
        snap = record.absence_snapshot
        start = snap.start_datetime.strftime("%d %b %Y") if snap.start_datetime else ""
        end = snap.end_datetime.strftime("%d %b %Y") if snap.end_datetime else ""
        ctx["period"] = f"{start} – {end}".strip(" –")

    run_notify_steps("rtw", "rtw_review", "bm_meeting", ctx)
    step = find_step_in_workflow("rtw", "bm_meeting")
    label = (step or {}).get("label") or "follow-up"
    _send_to_users(
        emails_for_step("rtw", "bm_meeting"),
        f"RTW referred — {staff_name}",
        (
            f"A return-to-work record has been referred to you ({label}).\n\n"
            f"Staff: {staff_name}\n"
            f"Absence: {ctx['period'] or ctx['absence_type']}\n"
            f"Referred by: {ctx['actor']}\n"
            f"{('Reason: ' + ctx['reason'] + chr(10)) if ctx['reason'] else ''}"
            f"\nOpen in My tasks: {ctx['tasks_url']}\n"
            f"View record: {ctx['request_url']}\n"
        ),
        importance="high",
    )


def safe_notify(func, *args, **kwargs):
    """Call a notify function without breaking the request if email fails."""
    try:
        func(*args, **kwargs)
    except Exception:
        logger.exception("Notification failed: %s", func.__name__)
