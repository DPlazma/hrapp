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
    addr = (user.email or "").strip()
    if addr:
        return addr

    try:
        from allauth.account.models import EmailAddress

        ea = (
            EmailAddress.objects.filter(user=user)
            .order_by("-primary", "-verified")
            .first()
        )
        if ea and (ea.email or "").strip():
            return ea.email.strip()
    except Exception:
        pass

    try:
        from allauth.socialaccount.models import SocialAccount

        from core.adapters import email_from_social_extra

        for sa in SocialAccount.objects.filter(user=user):
            found = email_from_social_extra(sa.extra_data)
            if found:
                return found
    except Exception:
        pass

    return None


def emails_for_step(workflow_key, step_id, exclude_user=None):
    """Emails for the covering person on a step (backup only if primary is away)."""
    from workflows.workflow_schema import active_user_ids_for_step

    step = find_step_in_workflow(workflow_key, step_id)
    if not step:
        return []
    emails = []
    for uid in active_user_ids_for_step(step, exclude_user=exclude_user):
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


def _planned_context(req, actor=None, *, decision=""):
    payment = ""
    if getattr(req, "payment_type", None):
        payment = req.get_payment_type_display() or ""
        if payment.lower() in {"", "not set"}:
            payment = ""
    cover = ""
    if req.cover_required is True:
        cover = "Yes"
    elif req.cover_required is False:
        cover = "No"
    ctx = {
        "requester": user_display(req.requester),
        "requester_email": user_email(req.requester) or "",
        "period": req.period_display(),
        "absence_type": req.absence_type,
        "reason": (req.reason or "").strip(),
        "category": (req.arbor_category_name or "").strip(),
        "payment": payment,
        "cover": cover,
        "bm_comments": (req.bm_comments or "").strip(),
        "head_comments": (req.head_comments or "").strip(),
        "status": req.get_status_display(),
        "request_url": absolute_url("workflows:request_detail", pk=req.pk),
        "tasks_url": absolute_url("workflows:my_tasks"),
        "actor": user_display(actor) if actor else "",
        "evidence_message": req.evidence_request_message or "",
        "decision": decision,
        "arbor_status": "",
    }
    ctx["details"] = _planned_details_lines(ctx)
    return ctx


def _planned_details_lines(ctx, *, include_decision_comments=True):
    """Request summary lines for staff decision emails."""
    lines = [
        f"When: {ctx['period']}",
        f"Type: {ctx['absence_type']}",
    ]
    if ctx.get("category"):
        lines.append(f"Category: {ctx['category']}")
    if ctx.get("payment"):
        lines.append(f"Paid / unpaid: {ctx['payment']}")
    if ctx.get("cover"):
        lines.append(f"Cover required: {ctx['cover']}")
    if ctx.get("reason"):
        lines.append(f"Reason: {ctx['reason']}")
    if include_decision_comments:
        if ctx.get("bm_comments"):
            lines.append(f"BM comments: {ctx['bm_comments']}")
        if ctx.get("head_comments"):
            lines.append(f"Head comments: {ctx['head_comments']}")
    return "\n".join(lines)


def _case_email_context(case, actor=None, *, decision="", notes=""):
    subject = case.subject_user
    ctx = {
        "requester": user_display(subject),
        "requester_email": user_email(subject) or "",
        "period": "",
        "absence_type": case.workflow_key.replace("_", " "),
        "reason": (notes or case.outcome_notes or "").strip(),
        "category": "",
        "payment": "",
        "cover": "",
        "bm_comments": "",
        "head_comments": (notes or "").strip(),
        "status": case.get_status_display(),
        "request_url": absolute_url("workflows:case_detail", pk=case.pk),
        "tasks_url": absolute_url("workflows:my_tasks"),
        "actor": user_display(actor) if actor else "",
        "evidence_message": "",
        "decision": decision or (case.outcome or "").replace("_", " ").title(),
        "arbor_status": "",
    }
    detail_lines = [f"Workflow: {case.workflow_key}"]
    if ctx["decision"]:
        detail_lines.append(f"Decision: {ctx['decision']}")
    if ctx["reason"]:
        detail_lines.append(f"Notes: {ctx['reason']}")
    ctx["details"] = "\n".join(detail_lines)
    return ctx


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
            "comments": "head_comments",
        }
        key = aliases.get(key, key)
        return str(context.get(key, match.group(0)))

    return re.sub(r"\{\{\s*([a-zA-Z_]+)\s*\}\}", repl, text)


def _recipients_for_email_tpl(tpl, context):
    to_addrs = []
    mode = (tpl.get("to_mode") or "requester").strip()
    if mode == "requester":
        addr = context.get("requester_email")
        if addr:
            to_addrs.append(addr)
    elif mode == "user" and tpl.get("to_user_id"):
        u = User.objects.filter(pk=tpl["to_user_id"], is_active=True).first()
        addr = user_email(u)
        if addr:
            to_addrs.append(addr)
    cc_addrs = []
    if tpl.get("cc_user_id"):
        u = User.objects.filter(pk=tpl["cc_user_id"], is_active=True).first()
        addr = user_email(u)
        if addr:
            cc_addrs.append(addr)
    return to_addrs, cc_addrs


def send_templated_email(tpl, context, *, notification_key=None, notify_context=None):
    """Send a workflow email template; optionally via notification settings."""
    subject = _substitute(tpl.get("subject") or "HR Portal notification", context)
    body = _substitute(tpl.get("body") or "", context)
    if not body.strip():
        body = (
            f"{context.get('requester', 'A staff member')} — "
            f"{context.get('period', '')}\n\n"
            f"Open: {context.get('request_url', '')}\n"
        )
    to_addrs, cc_addrs = _recipients_for_email_tpl(tpl, context)
    kwargs = {
        "cc_addrs": cc_addrs,
        "importance": tpl.get("importance") or "normal",
        "request_read_receipt": bool(tpl.get("request_read_receipt")),
    }
    if notification_key:
        return _notify_keyed(
            notification_key,
            subject,
            body,
            context=notify_context or {},
            fallback_emails=to_addrs,
            **kwargs,
        )
    return _send_to_users(to_addrs, subject, body, **kwargs)


def send_review_action_email(
    workflow_key,
    step_id,
    action,
    context,
    *,
    notification_key=None,
    notify_context=None,
    step_config=None,
):
    from workflows.workflow_schema import get_action_email_template

    tpl = get_action_email_template(
        workflow_key, step_id, action, step_config=step_config
    )
    if not tpl:
        return False, "No decision email configured for this action"
    return send_templated_email(
        tpl,
        context,
        notification_key=notification_key,
        notify_context=notify_context,
    )


def _send_to_users(addrs, subject, body, **kwargs):
    if not addrs:
        return False, "No recipient address"
    return send_portal_email(addrs, subject, body, **kwargs)


def _notify_keyed(key, subject, body, *, context=None, fallback_emails=None, **kwargs):
    from core.notification_rules import send_notification

    return send_notification(
        key,
        subject,
        body,
        context=context,
        fallback_emails=fallback_emails,
        **kwargs,
    )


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

        tpl = {
            "to_mode": mode,
            "to_user_id": step.get("email_to_user_id"),
            "cc_user_id": step.get("email_cc_user_id"),
            "subject": step.get("email_subject") or "HR Portal notification",
            "body": step.get("email_body") or "",
            "importance": step.get("email_importance") or "normal",
            "request_read_receipt": bool(step.get("email_request_read_receipt")),
        }
        # Prefer explicit recipient list already resolved for notify steps.
        subject = _substitute(tpl["subject"], context)
        body = _substitute(tpl["body"], context)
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
            importance=tpl["importance"],
            request_read_receipt=tpl["request_read_receipt"],
        )


def notify_planned_absence_submitted(req):
    ctx = _planned_context(req)
    run_notify_steps("planned_absence", "staff_request", "bm_review", ctx)
    step = find_step_in_workflow("planned_absence", "bm_review")
    label = (step or {}).get("label") or "review"
    return _notify_keyed(
        "planned_absence_submitted",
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
        context={"requester": req.requester},
        fallback_emails=emails_for_step("planned_absence", "bm_review"),
        importance="normal",
    )


def notify_planned_absence_forwarded(req, actor, from_step_id="bm_review", to_step_id="head_approval"):
    ctx = _planned_context(req, actor)
    run_notify_steps("planned_absence", from_step_id, to_step_id, ctx)
    step = find_step_in_workflow("planned_absence", to_step_id)
    label = (step or {}).get("label") or "the next reviewer"
    return _notify_keyed(
        "planned_absence_forwarded",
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
        context={"requester": req.requester},
        fallback_emails=emails_for_step("planned_absence", to_step_id),
    )


def notify_planned_absence_evidence_requested(req, actor):
    ctx = _planned_context(req, actor)
    return _notify_keyed(
        "planned_absence_evidence_requested",
        "Evidence needed on your time-off request",
        (
            f"Please upload evidence for your time-off request.\n\n"
            f"When: {ctx['period']}\n"
            f"Type: {ctx['absence_type']}\n"
            f"\nWhat we need:\n{ctx['evidence_message']}\n"
            f"\nUpload here: {ctx['request_url']}\n"
        ),
        context={"requester": req.requester},
        fallback_emails=user_email(req.requester),
        importance="high",
    )


def notify_planned_absence_evidence_submitted(req):
    ctx = _planned_context(req)
    step_id = "bm_review" if req.evidence_resume_status == "with_bm" else "head_approval"
    step = find_step_in_workflow("planned_absence", step_id)
    label = (step or {}).get("label") or "reviewer"
    return _notify_keyed(
        "planned_absence_evidence_submitted",
        f"Evidence uploaded — {user_display(req.requester)}",
        (
            f"{ctx['requester']} has uploaded evidence for their time-off request.\n\n"
            f"When: {ctx['period']}\n"
            f"Type: {ctx['absence_type']}\n"
            f"\nContinue review ({label}): {ctx['tasks_url']}\n"
            f"View request: {ctx['request_url']}\n"
        ),
        context={"requester": req.requester},
        fallback_emails=emails_for_step("planned_absence", step_id),
    )


def notify_planned_absence_declined(req, actor, step_id):
    step = find_step_in_workflow("planned_absence", step_id)
    label = (step or {}).get("label") or "Reviewer"
    ctx = _planned_context(req, actor, decision="Declined")
    if not ctx["actor"]:
        ctx["actor"] = label
    ctx["details"] = _planned_details_lines(ctx)
    return send_review_action_email(
        "planned_absence",
        step_id,
        "decline",
        ctx,
        notification_key="planned_absence_declined",
        notify_context={"requester": req.requester},
    )


def notify_planned_absence_approved(req, actor):
    ctx = _planned_context(req, actor, decision="Approved")
    ctx["arbor_status"] = (
        " and recorded in Arbor" if req.status == "synced" else ""
    )
    ctx["details"] = _planned_details_lines(ctx)
    run_notify_steps("planned_absence", "head_approval", "write_arbor", ctx)
    return send_review_action_email(
        "planned_absence",
        "head_approval",
        "approve",
        ctx,
        notification_key="planned_absence_approved",
        notify_context={"requester": req.requester},
    )


def _rtw_context(record, actor=None):
    staff_name = (
        record.absence_snapshot.staff_name
        if record.absence_snapshot_id
        else user_display(record.staff_user)
    )
    ctx = {
        "requester": staff_name,
        "requester_email": user_email(record.staff_user) or "",
        "period": "",
        "absence_type": (
            record.absence_snapshot.category_display
            if record.absence_snapshot_id
            else "Return to work"
        ),
        "reason": record.escalation_reason or "",
        "status": record.get_status_display(),
        "request_url": absolute_url("workflows:rtw_complete", pk=record.pk),
        "review_url": absolute_url("workflows:rtw_review", pk=record.pk),
        "tasks_url": absolute_url("workflows:my_tasks"),
        "actor": user_display(actor) if actor else "",
        "evidence_message": "",
    }
    if record.absence_snapshot_id:
        snap = record.absence_snapshot
        start = snap.start_datetime.strftime("%d %b %Y") if snap.start_datetime else ""
        end = snap.end_datetime.strftime("%d %b %Y") if snap.end_datetime else ""
        ctx["period"] = f"{start} – {end}".strip(" –")
    return ctx


def notify_rtw_created(record):
    """Tell staff to complete their return-to-work form."""
    return _send_rtw_staff_form_email(
        record,
        key="rtw_created",
        subject="Please complete your return-to-work form",
        intro=(
            "Your recent sickness absence has ended. Please complete a short "
            "return-to-work form in the HR Portal."
        ),
        run_workflow_notify=True,
    )


def notify_rtw_reminder(record, actor=None):
    """Re-send the staff RTW form email (HR chase-up)."""
    return _send_rtw_staff_form_email(
        record,
        key="rtw_reminder",
        subject="Reminder: please complete your return-to-work form",
        intro=(
            "This is a reminder from HR that your return-to-work form is still "
            "outstanding. Please complete it in the HR Portal as soon as you can."
        ),
        run_workflow_notify=False,
        actor=actor,
    )


def _send_rtw_staff_form_email(
    record, *, key, subject, intro, run_workflow_notify=False, actor=None
):
    ctx = _rtw_context(record, actor)
    if run_workflow_notify:
        run_notify_steps("rtw", None, "staff_rtw_form", ctx)
    return _notify_keyed(
        key,
        subject,
        (
            f"{intro}\n\n"
            f"Absence: {ctx['period'] or ctx['absence_type']}\n"
            f"\nComplete the form: {ctx['request_url']}\n"
        ),
        context={"subject": record.staff_user},
        fallback_emails=user_email(record.staff_user),
        importance="high",
    )


def notify_rtw_submitted(record):
    """Tell PA/HR that staff have submitted their RTW form."""
    ctx = _rtw_context(record)
    ctx["request_url"] = ctx["review_url"]
    run_notify_steps("rtw", "staff_rtw_form", "rtw_review", ctx)
    step = find_step_in_workflow("rtw", "rtw_review")
    label = (step or {}).get("label") or "PA / HR review"
    return _notify_keyed(
        "rtw_submitted",
        f"RTW form submitted — {ctx['requester']}",
        (
            f"{ctx['requester']} has completed their return-to-work form.\n\n"
            f"Absence: {ctx['period'] or ctx['absence_type']}\n"
            f"\nReview ({label}): {ctx['tasks_url']}\n"
            f"Open record: {ctx['review_url']}\n"
        ),
        context={"subject": record.staff_user},
        fallback_emails=emails_for_step(
            "rtw", "rtw_review", exclude_user=record.staff_user
        ),
    )


def notify_rtw_closed(record, actor):
    ctx = _rtw_context(record, actor)
    return _notify_keyed(
        "rtw_closed",
        "Your return-to-work record has been closed",
        (
            f"Your return-to-work form has been reviewed and closed.\n\n"
            f"Absence: {ctx['period'] or ctx['absence_type']}\n"
            f"Closed by: {ctx['actor']}\n"
        ),
        context={"subject": record.staff_user},
        fallback_emails=user_email(record.staff_user),
    )


def notify_rtw_escalated(record, actor):
    ctx = _rtw_context(record, actor)
    ctx["request_url"] = ctx["review_url"]
    run_notify_steps("rtw", "rtw_review", "bm_meeting", ctx)
    step = find_step_in_workflow("rtw", "bm_meeting")
    label = (step or {}).get("label") or "follow-up"
    return _notify_keyed(
        "rtw_escalated",
        f"RTW referred — {ctx['requester']}",
        (
            f"A return-to-work record has been referred to you ({label}).\n\n"
            f"Staff: {ctx['requester']}\n"
            f"Absence: {ctx['period'] or ctx['absence_type']}\n"
            f"Referred by: {ctx['actor']}\n"
            f"{('Reason: ' + ctx['reason'] + chr(10)) if ctx['reason'] else ''}"
            f"\nOpen in My tasks: {ctx['tasks_url']}\n"
            f"View record: {ctx['review_url']}\n"
        ),
        context={"subject": record.staff_user},
        fallback_emails=emails_for_step(
            "rtw", "bm_meeting", exclude_user=record.staff_user
        ),
        importance="high",
    )


def safe_notify(func, *args, **kwargs):
    """Call a notify function without breaking the request if email fails.

    Returns ``(ok, detail)`` when the notify function returns that shape,
    otherwise ``(True, "")`` on success or ``(False, error)`` on exception.
    """
    try:
        result = func(*args, **kwargs)
        if isinstance(result, tuple) and len(result) == 2:
            return result
        return True, ""
    except Exception as exc:
        logger.exception("Notification failed: %s", func.__name__)
        return False, str(exc)
