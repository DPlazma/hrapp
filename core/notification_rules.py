"""Central notification catalogue and dispatch rules."""

from __future__ import annotations

from copy import deepcopy

from django.contrib.auth import get_user_model

from core.models import NotificationSettings, WorkflowRoleConfig
from workflows.notifications import user_email

User = get_user_model()

# Recipient group keys usable in settings UI
RECIPIENT_GROUPS = {
    "hr_admins": "Probation",
    "business_manager": "Business Manager (workflow role)",
    "deputy_head": "Deputy Head (workflow role)",
    "head_teacher": "Head Teacher (workflow role)",
    "rtw_reviewer": "PA / HR reviewer (workflow role)",
    "assignee": "Step / case assignee (when applicable)",
    "subject": "Staff member the case is about",
    "requester": "Person who submitted the request",
    "policy_owners": "Policy responsible authors",
}

# Types of notification across the app
NOTIFICATION_TYPES = {
    "probation_suggestion": {
        "label": "Possible probation (new Arbor contract)",
        "description": "HR inbox alert when Arbor shows a new/future contract start.",
        "category": "Probation & cases",
        "default_enabled": False,
        "default_groups": ["hr_admins"],
        "uses_assignee": False,
    },
    "workflow_step_activated": {
        "label": "Workflow step ready",
        "description": "When a timed case step becomes active for someone.",
        "category": "Probation & cases",
        "default_enabled": True,
        "default_groups": ["assignee"],
        "uses_assignee": True,
    },
    "workflow_step_reminder": {
        "label": "Workflow step overdue reminder",
        "description": "Chase for outstanding timed workflow steps.",
        "category": "Probation & cases",
        "default_enabled": True,
        "default_groups": ["assignee"],
        "uses_assignee": True,
    },
    "rtw_created": {
        "label": "Return to work — form ready",
        "description": "Staff notified when an RTW form is due.",
        "category": "Return to work",
        "default_enabled": True,
        "default_groups": ["subject"],
        "uses_assignee": False,
    },
    "rtw_reminder": {
        "label": "Return to work — reminder",
        "description": "Manual/system reminder to complete RTW.",
        "category": "Return to work",
        "default_enabled": True,
        "default_groups": ["subject"],
        "uses_assignee": False,
    },
    "rtw_submitted": {
        "label": "Return to work — submitted for review",
        "description": "Reviewer notified after staff submit RTW.",
        "category": "Return to work",
        "default_enabled": True,
        "default_groups": ["rtw_reviewer"],
        "uses_assignee": False,
    },
    "rtw_closed": {
        "label": "Return to work — closed",
        "description": "Confirmation when RTW is closed.",
        "category": "Return to work",
        "default_enabled": True,
        "default_groups": ["subject"],
        "uses_assignee": False,
    },
    "rtw_escalated": {
        "label": "Return to work — escalated",
        "description": "BM notified when RTW is escalated.",
        "category": "Return to work",
        "default_enabled": True,
        "default_groups": ["business_manager"],
        "uses_assignee": False,
    },
    "planned_absence_submitted": {
        "label": "Planned absence — submitted",
        "description": "BM/DH notified of a new time-off request.",
        "category": "Planned absence",
        "default_enabled": True,
        "default_groups": ["business_manager", "deputy_head"],
        "uses_assignee": False,
    },
    "planned_absence_forwarded": {
        "label": "Planned absence — forwarded",
        "description": "Next reviewer notified.",
        "category": "Planned absence",
        "default_enabled": True,
        "default_groups": ["assignee"],
        "uses_assignee": True,
    },
    "planned_absence_evidence_requested": {
        "label": "Planned absence — evidence requested",
        "description": "Staff asked for evidence.",
        "category": "Planned absence",
        "default_enabled": True,
        "default_groups": ["requester"],
        "uses_assignee": False,
    },
    "planned_absence_evidence_submitted": {
        "label": "Planned absence — evidence submitted",
        "description": "Reviewer notified evidence is ready.",
        "category": "Planned absence",
        "default_enabled": True,
        "default_groups": ["assignee"],
        "uses_assignee": True,
    },
    "planned_absence_declined": {
        "label": "Planned absence — declined",
        "description": "Requester notified of decline.",
        "category": "Planned absence",
        "default_enabled": True,
        "default_groups": ["requester"],
        "uses_assignee": False,
    },
    "planned_absence_approved": {
        "label": "Planned absence — approved",
        "description": "Requester notified of approval.",
        "category": "Planned absence",
        "default_enabled": True,
        "default_groups": ["requester"],
        "uses_assignee": False,
    },
    "policy_review_due": {
        "label": "Policy review due",
        "description": "Authors reminded a policy review is due.",
        "category": "Policies",
        "default_enabled": True,
        "default_groups": ["policy_owners"],
        "uses_assignee": False,
    },
    "policy_ack_reminder": {
        "label": "Policy acknowledgement reminder",
        "description": "Staff reminded to acknowledge a policy.",
        "category": "Policies",
        "default_enabled": True,
        "default_groups": ["assignee"],
        "uses_assignee": True,
    },
    "policy_ack_digest": {
        "label": "Policy acknowledgement digest",
        "description": "Digest of outstanding policy acknowledgements.",
        "category": "Policies",
        "default_enabled": True,
        "default_groups": ["assignee"],
        "uses_assignee": True,
    },
}


def default_rules():
    rules = {}
    for key, meta in NOTIFICATION_TYPES.items():
        rules[key] = {
            "enabled": meta["default_enabled"],
            "groups": list(meta["default_groups"]),
            "user_ids": [],
        }
    return rules


def merged_rules(cfg=None):
    cfg = cfg or NotificationSettings.load()
    stored = cfg.rules if isinstance(cfg.rules, dict) else {}
    rules = default_rules()
    for key, rule in stored.items():
        if key not in rules or not isinstance(rule, dict):
            continue
        rules[key]["enabled"] = bool(rule.get("enabled", rules[key]["enabled"]))
        groups = rule.get("groups")
        if isinstance(groups, list):
            rules[key]["groups"] = [g for g in groups if g in RECIPIENT_GROUPS]
        user_ids = rule.get("user_ids")
        if isinstance(user_ids, list):
            rules[key]["user_ids"] = [
                int(uid) for uid in user_ids if str(uid).isdigit()
            ]
    return rules


def is_notification_enabled(key, cfg=None):
    rules = merged_rules(cfg)
    rule = rules.get(key)
    if not rule:
        return True
    return bool(rule.get("enabled"))


def _emails_for_group(group, context):
    emails = []
    if group == "hr_admins":
        from staff.models import StaffProfile

        for profile in StaffProfile.objects.filter(
            can_manage_probation=True, user__is_active=True
        ).select_related("user"):
            addr = user_email(profile.user)
            if addr:
                emails.append(addr)
        for profile in StaffProfile.objects.filter(
            role="admin", user__is_active=True
        ).select_related("user"):
            addr = user_email(profile.user)
            if addr:
                emails.append(addr)
        return emails

    if group in {
        "business_manager",
        "deputy_head",
        "head_teacher",
        "rtw_reviewer",
    }:
        from workflows.absence_status import pick_covering_user

        role = WorkflowRoleConfig.objects.filter(role_key=group).first()
        if role:
            # Backup is only notified while the primary is away.
            covering = pick_covering_user(role.assigned_user, role.backup_user)
            addr = user_email(covering)
            if addr:
                emails.append(addr)
        return emails

    user = context.get(group)
    if user is not None:
        addr = user_email(user)
        if addr:
            emails.append(addr)
    return emails


def resolve_recipients(key, *, context=None, fallback_emails=None):
    """
    Build recipient list for a notification key.

    context may include: assignee, subject, requester, policy_owners (iterable of users)
    fallback_emails: used when the rule still wants those people but groups are empty,
    or as legacy behaviour when groups include dynamic roles already resolved by caller.
    """
    context = context or {}
    rules = merged_rules()
    rule = rules.get(key) or {"enabled": True, "groups": [], "user_ids": []}
    if not rule.get("enabled"):
        return []

    emails = []
    groups = rule.get("groups") or []
    for group in groups:
        if group == "policy_owners":
            for u in context.get("policy_owners") or []:
                addr = user_email(u)
                if addr:
                    emails.append(addr)
            continue
        emails.extend(_emails_for_group(group, context))

    if rule.get("user_ids"):
        for u in User.objects.filter(pk__in=rule["user_ids"], is_active=True):
            addr = user_email(u)
            if addr:
                emails.append(addr)

    # If no groups/users configured but we have fallback (legacy assignee list), use it
    if not emails and fallback_emails:
        if isinstance(fallback_emails, str):
            fallback_emails = [fallback_emails]
        emails.extend(fallback_emails)

    # Deduplicate preserving order
    seen = set()
    out = []
    for addr in emails:
        a = (addr or "").strip().lower()
        if not a or a in seen:
            continue
        seen.add(a)
        out.append(addr.strip())
    return out


def send_notification(key, subject, body, *, context=None, fallback_emails=None, **kwargs):
    """Send if enabled; returns (ok, detail)."""
    from core.email import send_portal_email

    if not is_notification_enabled(key):
        return False, f"Notification “{key}” disabled in settings"

    to_addrs = resolve_recipients(
        key, context=context, fallback_emails=fallback_emails
    )
    if not to_addrs:
        return False, "No recipients after notification settings"

    return send_portal_email(to_addrs, subject, body, **kwargs)
