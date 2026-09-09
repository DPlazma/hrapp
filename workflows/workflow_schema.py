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
    },
    "review": {
        "label": "Review / decide",
        "description": "Someone reviews and chooses an action",
        "has_assignee": True,
        "has_email": False,
        "has_form": False,
        "has_actions": True,
        "has_capture": True,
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
    ("request_evidence", "Request evidence from staff"),
]

CAPTURE_CHOICES = [
    ("payment_type", "Paid / unpaid"),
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

ASSIGNEE_MODES = [
    ("user", "Named person"),
    ("requester", "The staff member who started it"),
    ("previous", "Person from a previous step"),
]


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
        "capture": ["payment_type", "cover_required", "comments"],
        "notes": "First review — set paid/unpaid and cover, then send to Head.",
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
        "capture": ["comments"],
        "notes": "Final approval before writing to Arbor.",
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
        "actions": ["close"],
        "capture": ["comments"],
        "notes": "Only used when PA/HR escalates.",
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
]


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
        if meta["has_form"] and not step.get("form_key") and not form_key:
            errors.append(f"Step {i}: choose which form to use.")
        if meta["has_actions"]:
            actions = step.get("actions") or []
            if not actions:
                errors.append(f"Step {i}: choose at least one action (approve, decline, etc.).")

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


def user_matches_step(user, step):
    if not user or not user.is_authenticated:
        return False
    if user.is_staff:
        return True
    mode = step.get("assignee_mode") or "user"
    if mode == "user":
        return user.id in {
            step.get("assignee_user_id"),
            step.get("backup_user_id"),
        }
    return False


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
        "show_payment_type": "payment_type" in capture_set,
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
