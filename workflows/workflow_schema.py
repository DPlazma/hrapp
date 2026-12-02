"""Workflow definition schema — triggers, step types, defaults, validation."""

from copy import deepcopy


TRIGGERS = {
    "staff_form": {
        "label": "Staff submits a form",
        "description": "Starts when a staff member fills in the linked form",
        "needs_form": True,
    },
    "arbor_sickness_end": {
        "label": "Sickness ends in Arbor",
        "description": "Starts when the portal detects a sickness absence has ended",
        "needs_form": False,
    },
    "manual": {
        "label": "Started manually",
        "description": "An admin or HR user starts this workflow",
        "needs_form": False,
    },
}

STEP_TYPES = {
    "form": {
        "label": "Fill in a form",
        "description": "Someone completes form questions",
        "has_assignee": True,
        "has_email": False,
        "has_form": True,
        "has_actions": False,
        "has_capture": False,
        "has_prior": True,
    },
    "review": {
        "label": "Review / decide",
        "description": "Someone reviews and chooses an action",
        "has_assignee": True,
        "has_email": False,
        "has_form": False,
        "has_actions": True,
        "has_capture": True,
        "has_prior": True,
    },
    "wait": {
        "label": "Wait until a date",
        "description": "Pause until a due date counted from the case start date",
        "has_assignee": False,
        "has_email": False,
        "has_form": False,
        "has_actions": False,
        "has_capture": False,
        "has_wait": True,
    },
    "notify": {
        "label": "Send notification",
        "description": "Send an email to someone about this request",
        "has_assignee": False,
        "has_email": True,
        "has_form": False,
        "has_actions": False,
        "has_capture": False,
    },
    "write_arbor": {
        "label": "Write to Arbor",
        "description": "Create or update a staff absence in Arbor",
        "has_assignee": False,
        "has_email": False,
        "has_form": False,
        "has_actions": False,
        "has_capture": False,
    },
    "close": {
        "label": "Close workflow",
        "description": "Mark the request complete",
        "has_assignee": False,
        "has_email": False,
        "has_form": False,
        "has_actions": False,
        "has_capture": False,
    },
}

ACTION_CHOICES = [
    ("forward", "Forward to next step"),
    ("approve", "Approve"),
    ("decline", "Decline"),
    ("close", "Close — no further action"),
    ("escalate", "Escalate / refer on"),
    ("further_action", "Further action required"),
    ("request_evidence", "Request evidence from staff"),
]

CAPTURE_CHOICES = [
    ("arbor_category", "Arbor absence category"),
    ("cover_required", "Cover required?"),
    ("comments", "Comments / notes"),
]

# How each action appears on review screens (label can be overridden per screen).
ACTION_UI = {
    "forward": {
        "label": "Forward to next step",
        "btn_class": "btn-primary",
        "confirm": False,
    },
    "approve": {
        "label": "Approve & write to Arbor",
        "btn_class": "btn-success",
        "confirm": False,
    },
    "decline": {
        "label": "Decline",
        "btn_class": "btn-outline-danger",
        "confirm": True,
        "confirm_message": "Decline this request?",
    },
    "close": {
        "label": "Close — no further action",
        "btn_class": "btn-success",
        "confirm": False,
    },
    "escalate": {
        "label": "Escalate / refer on",
        "btn_class": "btn-warning",
        "confirm": False,
    },
    "further_action": {
        "label": "Further action required",
        "btn_class": "btn-warning",
        "confirm": False,
    },
    "request_evidence": {
        "label": "Request evidence",
        "btn_class": "btn-outline-warning",
        "confirm": False,
    },
}

EMAIL_TO_MODES = [
    ("requester", "The staff member who started it"),
    ("user", "A named person"),
]

EMAIL_IMPORTANCE = [
    ("normal", "Normal"),
    ("high", "High"),
    ("low", "Low"),
]

WAIT_UNITS = [
    ("seconds", "Seconds"),
    ("minutes", "Minutes"),
    ("hours", "Hours"),
    ("days", "Days"),
    ("weeks", "Weeks"),
    ("months", "Months"),
]

WAIT_FROM_MODES = [
    ("previous_step", "When the previous step finished"),
    ("case_start", "When the case started"),
]

SHOW_PRIOR_MODES = [
    ("off", "Don’t show"),
    ("all", "All previous forms & reviews"),
    ("selected", "Selected earlier steps…"),
]


# Remove old track-only wait keys from the builder; keep constant empty for safety
WAIT_TRACK_KEYS = []

ASSIGNEE_MODES = [
    ("user", "Named person"),
    ("requester", "The staff member who started it"),
    ("choose_at_start", "Chosen when case starts"),
    ("previous", "Person from a previous step"),
    ("line_manager", "Subject's line manager (profile)"),
    ("pathway_lead", "Subject's pathway lead (profile)"),
    ("role", "Portal role (e.g. Head Teacher)"),
]

# Friendly labels when legacy profile modes appear as start pickers
LEGACY_START_SLOT_LABELS = {
    "line_manager": "Line manager",
    "pathway_lead": "Pathway lead",
}

# Review actions that can email the requester (or another person) when chosen.
DECISION_EMAIL_ACTIONS = ("approve", "decline", "close")

EMAIL_PLACEHOLDER_HELP = (
    "Placeholders: {{requester}}, {{period}}, {{type}}, {{category}}, "
    "{{payment}}, {{cover}}, {{reason}}, {{bm_comments}}, {{head_comments}}, "
    "{{actor}}, {{decision}}, {{status}}, {{details}}, {{link}}"
)

DEFAULT_DECLINE_ACTION_EMAIL = {
    "enabled": True,
    "to_mode": "requester",
    "to_user_id": None,
    "cc_user_id": None,
    "subject": "Your time-off request was declined",
    "body": (
        "Your time-off request was declined.\n\n"
        "Decision: {{decision}}\n"
        "Declined by: {{actor}}\n\n"
        "{{details}}\n\n"
        "View details: {{link}}\n"
    ),
    "importance": "normal",
    "request_read_receipt": False,
}

DEFAULT_APPROVE_ACTION_EMAIL = {
    "enabled": True,
    "to_mode": "requester",
    "to_user_id": None,
    "cc_user_id": None,
    "subject": "Your time-off request was approved",
    "body": (
        "Your time-off request has been approved{{arbor_status}}.\n\n"
        "Decision: {{decision}}\n"
        "Approved by: {{actor}}\n\n"
        "{{details}}\n\n"
        "View details: {{link}}\n"
    ),
    "importance": "normal",
    "request_read_receipt": False,
}

DEFAULT_GENERIC_DECISION_EMAIL = {
    "enabled": True,
    "to_mode": "requester",
    "to_user_id": None,
    "cc_user_id": None,
    "subject": "Update on your HR request — {{decision}}",
    "body": (
        "Hello {{requester}},\n\n"
        "There is an update on your request in the HR portal.\n\n"
        "Decision: {{decision}}\n"
        "By: {{actor}}\n\n"
        "{{details}}\n\n"
        "View details: {{link}}\n"
    ),
    "importance": "normal",
    "request_read_receipt": False,
}


def default_action_email(action, *, planned_absence=False):
    if planned_absence and action == "approve":
        return deepcopy(DEFAULT_APPROVE_ACTION_EMAIL)
    if planned_absence and action == "decline":
        return deepcopy(DEFAULT_DECLINE_ACTION_EMAIL)
    tpl = deepcopy(DEFAULT_GENERIC_DECISION_EMAIL)
    if action == "decline":
        tpl["subject"] = "Your request was declined"
    elif action == "approve":
        tpl["subject"] = "Your request was approved"
    elif action == "close":
        tpl["subject"] = "Your request has been closed"
    return tpl


def with_decision_email_defaults(workflow_key, steps):
    """Fill missing action_emails so the editor shows the live defaults."""
    steps = deepcopy(steps or [])
    planned = workflow_key == "planned_absence"
    for step in steps:
        if step.get("type") != "review":
            continue
        actions = list(step.get("actions") or [])
        emails = dict(step.get("action_emails") or {})
        for action in actions:
            if action not in DECISION_EMAIL_ACTIONS:
                continue
            if action in emails and isinstance(emails[action], dict):
                continue
            emails[action] = default_action_email(action, planned_absence=planned)
        step["action_emails"] = emails
    return steps


DEFAULT_PLANNED_ABSENCE_STEPS = [
    {
        "id": "staff_request",
        "type": "form",
        "label": "Staff request form",
        "assignee_mode": "requester",
        "assignee_user_id": None,
        "backup_user_id": None,
        "form_key": "planned_absence",
        "actions": [],
        "capture": [],
        "notes": "",
    },
    {
        "id": "bm_review",
        "type": "review",
        "label": "Business Manager / Deputy review",
        "assignee_mode": "user",
        "assignee_user_id": None,
        "backup_user_id": None,
        "form_key": "",
        "actions": ["forward", "decline", "request_evidence"],
        "capture": ["arbor_category", "cover_required", "comments"],
        "notes": "First review — set Arbor absence category and cover, then send to Head.",
        "action_emails": {
            "decline": deepcopy(DEFAULT_DECLINE_ACTION_EMAIL),
        },
    },
    {
        "id": "head_approval",
        "type": "review",
        "label": "Head Teacher approval",
        "assignee_mode": "user",
        "assignee_user_id": None,
        "backup_user_id": None,
        "form_key": "",
        "actions": ["approve", "decline", "request_evidence"],
        "capture": ["arbor_category", "comments"],
        "notes": "Final approval before writing to Arbor.",
        "action_emails": {
            "approve": deepcopy(DEFAULT_APPROVE_ACTION_EMAIL),
            "decline": deepcopy(DEFAULT_DECLINE_ACTION_EMAIL),
        },
    },
    {
        "id": "write_arbor",
        "type": "write_arbor",
        "label": "Write approved absence to Arbor",
        "assignee_mode": "user",
        "assignee_user_id": None,
        "backup_user_id": None,
        "form_key": "",
        "actions": [],
        "capture": [],
        "notes": "Runs after Head approval.",
    },
]

DEFAULT_RTW_STEPS = [
    {
        "id": "staff_rtw_form",
        "type": "form",
        "label": "Staff return-to-work form",
        "assignee_mode": "requester",
        "assignee_user_id": None,
        "backup_user_id": None,
        "form_key": "rtw",
        "actions": [],
        "capture": [],
        "notes": "Staff complete after sickness ends in Arbor.",
    },
    {
        "id": "rtw_review",
        "type": "review",
        "label": "PA / HR review",
        "assignee_mode": "user",
        "assignee_user_id": None,
        "backup_user_id": None,
        "form_key": "",
        "actions": ["close", "escalate"],
        "capture": ["comments"],
        "notes": "Close if OK, or refer to Business Manager for a meeting.",
    },
    {
        "id": "bm_meeting",
        "type": "review",
        "label": "Business Manager follow-up",
        "assignee_mode": "user",
        "assignee_user_id": None,
        "backup_user_id": None,
        "form_key": "",
        "actions": ["close", "further_action"],
        "capture": ["comments"],
        "notes": "Only used when PA/HR escalates. Close or flag for further action.",
    },
]

DEFAULT_WORKFLOWS = [
    {
        "key": "planned_absence",
        "name": "Planned absence",
        "description": "Staff request time off → BM/DH review → Head approval → Arbor",
        "trigger": "staff_form",
        "form_key": "planned_absence",
        "steps": DEFAULT_PLANNED_ABSENCE_STEPS,
    },
    {
        "key": "rtw",
        "name": "Return to work",
        "description": "Sickness ends in Arbor → staff form → PA/HR review → optional BM",
        "trigger": "arbor_sickness_end",
        "form_key": "rtw",
        "steps": DEFAULT_RTW_STEPS,
    },
    {
        "key": "probation",
        "name": "Probation",
        "description": (
            "Timed probation: line manager review → pathway lead review → "
            "Head Teacher final meeting"
        ),
        "trigger": "manual",
        "form_key": "",
        "steps": None,  # filled below to avoid circular import at module load
    },
]

# Late-bind probation steps (defined in workflows.probation)
def _bind_probation_steps():
    from workflows.probation import default_probation_steps

    for wf in DEFAULT_WORKFLOWS:
        if wf["key"] == "probation" and wf["steps"] is None:
            wf["steps"] = default_probation_steps()


_bind_probation_steps()


# Maps legacy Who-does-what roles onto seeded workflow steps
LEGACY_ROLE_TO_STEP = {
    "business_manager": [("planned_absence", "bm_review", "primary"), ("rtw", "bm_meeting", "primary")],
    "deputy_head": [("planned_absence", "bm_review", "backup")],
    "head_teacher": [("planned_absence", "head_approval", "primary")],
    "rtw_reviewer": [("rtw", "rtw_review", "primary")],
}


def slugify_step_id(text):
    import re

    base = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:40]
    return base or "step"


def validate_workflow_definition(name, trigger, form_key, steps):
    errors = []
    if not (name or "").strip():
        errors.append("Please give the workflow a name.")
    if trigger not in TRIGGERS:
        errors.append("Choose a valid trigger.")
    else:
        if TRIGGERS[trigger]["needs_form"] and not form_key:
            errors.append("This trigger needs a form selected.")
    if not isinstance(steps, list) or not steps:
        errors.append("Add at least one step.")
        return errors

    seen = set()
    for i, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            errors.append(f"Step {i} is invalid.")
            continue
        stype = step.get("type")
        if stype not in STEP_TYPES:
            errors.append(f"Step {i}: unknown step type.")
            continue
        label = (step.get("label") or "").strip()
        if not label:
            errors.append(f"Step {i}: enter a label.")
        sid = (step.get("id") or "").strip()
        if not sid:
            errors.append(f"Step {i}: missing step ID.")
        elif sid in seen:
            errors.append(f"Step {i}: duplicate step ID “{sid}”.")
        else:
            seen.add(sid)

        meta = STEP_TYPES[stype]
        if meta["has_assignee"]:
            mode = step.get("assignee_mode") or "user"
            valid_modes = {m[0] for m in ASSIGNEE_MODES}
            if mode not in valid_modes:
                errors.append(f"Step {i}: choose who does this step.")
            if mode == "choose_at_start":
                slot = (step.get("start_slot") or "").strip()
                if not slot:
                    errors.append(
                        f"Step {i}: give a short key for “chosen when case starts” "
                        "(e.g. line_manager)."
                    )
            if mode == "role" and not (step.get("assignee_role") or "").strip():
                errors.append(f"Step {i}: choose which portal role does this step.")
            if mode == "user" and not step.get("assignee_user_id") and not step.get("backup_user_id"):
                # Soft warning only — allow saving unassigned while setting up
                pass
        if meta.get("has_email"):
            to_mode = step.get("email_to_mode") or "requester"
            if to_mode not in {"requester", "user"}:
                errors.append(f"Step {i}: choose who the email goes to.")
            if to_mode == "user" and not step.get("email_to_user_id"):
                errors.append(f"Step {i}: choose who receives the email.")
            if not (step.get("email_subject") or "").strip():
                errors.append(f"Step {i}: enter an email subject.")
            if not (step.get("email_body") or "").strip():
                errors.append(f"Step {i}: enter an email body.")
            importance = step.get("email_importance") or "normal"
            if importance not in {"normal", "high", "low"}:
                errors.append(f"Step {i}: choose email importance.")
        if meta.get("has_wait"):
            amount = step.get("wait_amount", step.get("wait_months"))
            unit = (step.get("wait_unit") or "").strip()
            from_when = (step.get("wait_from") or "").strip()
            # Legacy track keys still validate as configured
            legacy_key = (step.get("wait_months_key") or "").strip()
            if legacy_key and amount is None:
                pass  # allowed until migrated
            else:
                try:
                    amount_int = int(amount)
                    if amount_int < 0:
                        raise ValueError
                except (TypeError, ValueError):
                    errors.append(
                        f"Step {i}: set how long to wait (a whole number, 0 or more)."
                    )
                valid_units = {u[0] for u in WAIT_UNITS}
                if unit and unit not in valid_units:
                    errors.append(f"Step {i}: choose a wait unit (days, months, …).")
                if not unit and not legacy_key:
                    errors.append(f"Step {i}: choose a wait unit (days, months, …).")
                valid_from = {f[0] for f in WAIT_FROM_MODES}
                if from_when and from_when not in valid_from:
                    errors.append(f"Step {i}: choose when the wait starts counting.")
                if not from_when and not legacy_key:
                    # Default implied as previous_step for new steps
                    pass
        if meta["has_form"] and not step.get("form_key") and not form_key:
            errors.append(f"Step {i}: choose which form to use.")
        if meta["has_actions"]:
            actions = step.get("actions") or []
            if not actions:
                errors.append(f"Step {i}: choose at least one action (approve, decline, etc.).")
            action_emails = step.get("action_emails") or {}
            if action_emails and not isinstance(action_emails, dict):
                errors.append(f"Step {i}: decision emails must be a map of actions.")
            elif isinstance(action_emails, dict):
                for action, tpl in action_emails.items():
                    if action not in DECISION_EMAIL_ACTIONS:
                        continue
                    if not isinstance(tpl, dict):
                        errors.append(f"Step {i}: email for “{action}” is invalid.")
                        continue
                    if tpl.get("enabled") is False:
                        continue
                    if action not in actions:
                        continue
                    if not (tpl.get("subject") or "").strip():
                        errors.append(
                            f"Step {i}: enter a subject for the “{action}” email, "
                            "or turn that email off."
                        )
                    if not (tpl.get("body") or "").strip():
                        errors.append(
                            f"Step {i}: enter a body for the “{action}” email, "
                            "or turn that email off."
                        )
                    to_mode = tpl.get("to_mode") or "requester"
                    if to_mode not in {"requester", "user"}:
                        errors.append(
                            f"Step {i}: choose who the “{action}” email goes to."
                        )
                    if to_mode == "user" and not tpl.get("to_user_id"):
                        errors.append(
                            f"Step {i}: choose who receives the “{action}” email."
                        )
        if meta.get("has_prior"):
            mode = (step.get("show_prior") or "").strip() or (
                "all" if stype == "review" else "off"
            )
            valid_prior = {m[0] for m in SHOW_PRIOR_MODES}
            if mode not in valid_prior:
                errors.append(f"Step {i}: choose how earlier answers are shown.")
            if mode == "selected":
                ids = step.get("show_prior_step_ids") or []
                if not isinstance(ids, list) or not ids:
                    errors.append(
                        f"Step {i}: pick at least one earlier step to show, "
                        "or choose “All previous”."
                    )

    return errors


def apply_legacy_role_assignees(steps_by_key):
    """Copy WorkflowRoleConfig people into default workflow steps (first seed only)."""
    from core.models import WorkflowRoleConfig

    steps_by_key = {k: deepcopy(v) for k, v in steps_by_key.items()}
    for role in WorkflowRoleConfig.objects.select_related("assigned_user", "backup_user"):
        mappings = LEGACY_ROLE_TO_STEP.get(role.role_key, [])
        for wf_key, step_id, slot in mappings:
            steps = steps_by_key.get(wf_key)
            if not steps:
                continue
            for step in steps:
                if step["id"] != step_id:
                    continue
                if slot == "primary" and role.assigned_user_id:
                    step["assignee_user_id"] = role.assigned_user_id
                    if role.backup_user_id:
                        step["backup_user_id"] = role.backup_user_id
                elif slot == "backup" and role.assigned_user_id:
                    if not step.get("backup_user_id"):
                        step["backup_user_id"] = role.assigned_user_id
                    if role.backup_user_id and not step.get("assignee_user_id"):
                        # prefer existing primary; only fill if empty
                        pass
    return steps_by_key


def step_primary_backup_ids(step):
    """Return ``(primary_user_id, backup_user_id)`` for a step (user or role mode)."""
    if not step:
        return None, None
    mode = step.get("assignee_mode") or "user"
    if mode == "role":
        from core.models import WorkflowRoleConfig

        role_key = (step.get("assignee_role") or "").strip()
        if not role_key:
            return None, None
        try:
            cfg = WorkflowRoleConfig.objects.get(role_key=role_key)
        except WorkflowRoleConfig.DoesNotExist:
            return None, None
        return cfg.assigned_user_id, cfg.backup_user_id
    if mode != "user":
        return None, None
    return step.get("assignee_user_id") or None, step.get("backup_user_id") or None


def suggested_alternate_for_subject(step, subject_user):
    """
    When the subject is named on a review step, prefer the other named person.

    Prefers a present backup/primary (absence-aware). Returns an active User,
    or None if no suitable alternate is configured.
    """
    if not subject_user or not getattr(subject_user, "pk", None):
        return None
    from django.contrib.auth import get_user_model

    from workflows.absence_status import pick_covering_user

    User = get_user_model()
    primary_id, backup_id = step_primary_backup_ids(step)
    subject_id = subject_user.pk

    def load(uid):
        if not uid or uid == subject_id:
            return None
        return User.objects.filter(pk=uid, is_active=True).first()

    primary = load(primary_id)
    backup = load(backup_id)
    # Prefer whoever would cover the step while excluding the subject.
    return pick_covering_user(primary, backup)


def active_user_ids_for_step(step, when=None, exclude_user=None):
    """User ids who should receive tasks/notifications for this step right now."""
    from workflows.absence_status import covering_user_ids

    primary_id, backup_id = step_primary_backup_ids(step)
    return covering_user_ids(
        primary_id, backup_id, when=when, exclude_user=exclude_user
    )


def user_is_named_on_step(user, step):
    """True when this person is the step's assignee or backup.

    Staff access does not count. That still lets an admin open a review,
    but it should not fill their personal task list.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    primary_id, backup_id = step_primary_backup_ids(step)
    return user.pk in {primary_id, backup_id} - {None}


def user_is_active_on_step(user, step, when=None):
    """True when this person is the covering assignee (backup only if primary away)."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return user.pk in set(active_user_ids_for_step(step, when=when))


def user_matches_step(user, step):
    if not user or not user.is_authenticated:
        return False
    return user_is_named_on_step(user, step)


def start_assignee_slots(steps):
    """
    Unique people pickers required when starting a case.

    Steps with assignee_mode=choose_at_start contribute a slot.
    Legacy line_manager / pathway_lead modes also appear so existing
    probation definitions still prompt at start.
    """
    slots = []
    seen = set()
    for step in steps or []:
        if not isinstance(step, dict):
            continue
        if not STEP_TYPES.get(step.get("type"), {}).get("has_assignee"):
            continue
        mode = (step.get("assignee_mode") or "").strip()
        if mode == "choose_at_start":
            key = (step.get("start_slot") or step.get("id") or "").strip()
            if not key or key in seen:
                continue
            seen.add(key)
            label = (
                (step.get("start_slot_label") or "").strip()
                or LEGACY_START_SLOT_LABELS.get(key)
                or (step.get("label") or key).strip()
            )
            slots.append({"key": key, "label": label})
        elif mode in LEGACY_START_SLOT_LABELS:
            key = mode
            if key in seen:
                continue
            seen.add(key)
            slots.append({"key": key, "label": LEGACY_START_SLOT_LABELS[key]})
    return slots


def find_step(workflow, step_id):
    for step in workflow.steps or []:
        if step.get("id") == step_id:
            return step
    return None


def get_workflow_steps(workflow_key):
    from workflows.models import WorkflowDefinition

    wf = WorkflowDefinition.get_active(workflow_key)
    if wf and wf.steps:
        return list(wf.steps)
    for wf_def in DEFAULT_WORKFLOWS:
        if wf_def["key"] == workflow_key:
            return deepcopy(wf_def["steps"])
    return []


def _normalize_action_email_tpl(tpl, *, workflow_key="", action=""):
    if not isinstance(tpl, dict):
        return None
    if tpl.get("enabled") is False:
        return None
    subject = (tpl.get("subject") or "").strip()
    body = (tpl.get("body") or "").strip()
    if not subject and not body:
        if workflow_key == "planned_absence" and action in {"approve", "decline"}:
            fallback = default_action_email(action, planned_absence=True)
            subject = fallback["subject"]
            body = fallback["body"]
            tpl = {**fallback, **tpl}
        else:
            return None
    return {
        "enabled": True,
        "to_mode": tpl.get("to_mode") or "requester",
        "to_user_id": tpl.get("to_user_id"),
        "cc_user_id": tpl.get("cc_user_id"),
        "subject": subject or "HR Portal notification",
        "body": body,
        "importance": tpl.get("importance") or "normal",
        "request_read_receipt": bool(tpl.get("request_read_receipt")),
    }


def get_action_email_template(workflow_key, step_id, action, *, step_config=None):
    """Return the editable decision-email config for a review action, or None."""
    if action not in DECISION_EMAIL_ACTIONS:
        return None
    emails = None
    if isinstance(step_config, dict):
        emails = step_config.get("action_emails") or {}
    if not isinstance(emails, dict) or action not in emails:
        steps = get_workflow_steps(workflow_key)
        step = next((s for s in steps if s.get("id") == step_id), None)
        if not step:
            step = default_step(workflow_key, step_id)
        emails = (step or {}).get("action_emails") or {}
    tpl = emails.get(action) if isinstance(emails, dict) else None
    if not isinstance(tpl, dict):
        if workflow_key == "planned_absence" and action in {"approve", "decline"}:
            tpl = default_action_email(action, planned_absence=True)
        else:
            return None
    return _normalize_action_email_tpl(
        tpl, workflow_key=workflow_key or "", action=action
    )


def default_step(workflow_key, step_id):
    for wf in DEFAULT_WORKFLOWS:
        if wf["key"] != workflow_key:
            continue
        for step in wf["steps"]:
            if step["id"] == step_id:
                return deepcopy(step)
    return None


def get_next_step(workflow_key, step_id):
    steps = get_workflow_steps(workflow_key)
    for i, step in enumerate(steps):
        if step.get("id") == step_id and i + 1 < len(steps):
            return steps[i + 1]
    return None


def steps_between(workflow_key, from_step_id, until_step_id):
    """Steps strictly after from_step_id until until_step_id (exclusive)."""
    steps = get_workflow_steps(workflow_key)
    collecting = False
    for step in steps:
        if step.get("id") == from_step_id:
            collecting = True
            continue
        if not collecting:
            continue
        if step.get("id") == until_step_id:
            break
        yield step


def default_action_label_overrides(workflow_key, step_id):
    """Button labels based on the next step in the workflow definition."""
    nxt = get_next_step(workflow_key, step_id)
    if not nxt:
        return {}
    name = (nxt.get("label") or "next step").strip()
    overrides = {
        "forward": f"Forward to {name}",
        "escalate": f"Escalate to {name}",
    }
    nxt_type = nxt.get("type")
    if nxt_type == "write_arbor":
        overrides["approve"] = f"Approve — {name}"
    elif nxt_type == "review":
        overrides["approve"] = f"Approve & forward to {name}"
    elif nxt_type == "close":
        overrides["close"] = f"Close — {name}"
    return overrides


def get_review_config(workflow_key, step_id, *, supported_actions=None, label_overrides=None):
    """
    Resolve actions/capture for a review screen from the active workflow definition.
    Falls back to seeded defaults if the step is missing.
    """
    from workflows.models import WorkflowDefinition

    wf = WorkflowDefinition.get_active(workflow_key)
    step = find_step(wf, step_id) if wf else None
    if not step:
        step = default_step(workflow_key, step_id) or {}

    allowed = list(step.get("actions") or [])
    if supported_actions is not None:
        supported = set(supported_actions)
        allowed = [a for a in allowed if a in supported]

    capture = list(step.get("capture") or [])
    capture_set = set(capture)
    auto_labels = default_action_label_overrides(workflow_key, step_id)
    label_overrides = {**auto_labels, **(label_overrides or {})}
    next_step = get_next_step(workflow_key, step_id)

    action_buttons = []
    for key in allowed:
        if key == "request_evidence":
            # Rendered in its own panel (needs a message field).
            continue
        ui = dict(ACTION_UI.get(key, {"label": key, "btn_class": "btn-secondary", "confirm": False}))
        if key in label_overrides:
            ui["label"] = label_overrides[key]
        ui["key"] = key
        action_buttons.append(ui)

    return {
        "step": step,
        "step_label": step.get("label") or step_id,
        "actions": allowed,
        "action_set": set(allowed),
        "action_buttons": action_buttons,
        "capture": capture,
        "capture_set": capture_set,
        "show_arbor_category": (
            "arbor_category" in capture_set or "payment_type" in capture_set
        ),
        "show_cover_required": "cover_required" in capture_set,
        "show_comments": "comments" in capture_set,
        "show_request_evidence": "request_evidence" in set(allowed),
        "next_step": next_step,
        "next_step_label": (next_step or {}).get("label") or "",
    }


def user_can_act_on(user, workflow_key, step_id):
    from workflows.models import WorkflowDefinition

    wf = WorkflowDefinition.get_active(workflow_key)
    if not wf:
        return False
    step = find_step(wf, step_id)
    if not step:
        return False
    return user_matches_step(user, step)


def workflow_labels_for_user(user_id):
    """Human labels of steps this user is assigned to (for Users & access)."""
    from workflows.models import WorkflowDefinition

    labels = []
    for wf in WorkflowDefinition.objects.filter(is_active=True):
        for step in wf.steps or []:
            if user_id in {step.get("assignee_user_id"), step.get("backup_user_id")}:
                role = "backup" if user_id == step.get("backup_user_id") and user_id != step.get(
                    "assignee_user_id"
                ) else "primary"
                suffix = " (backup)" if role == "backup" else ""
                labels.append(f"{wf.name}: {step.get('label', step.get('id'))}{suffix}")
    return labels
