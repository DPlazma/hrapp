"""Form builder field types and schema validation."""

from workflows.workflow_schema import get_workflow_steps


FIELD_TYPES = {
    "short_text": {
        "label": "Short answer",
        "description": "Single line of text",
        "has_filled_by": True,
        "has_required": True,
        "has_options": False,
    },
    "long_text": {
        "label": "Long answer",
        "description": "Paragraph box",
        "has_filled_by": True,
        "has_required": True,
        "has_options": False,
    },
    "yes_no": {
        "label": "Yes / No",
        "description": "Radio buttons",
        "has_filled_by": True,
        "has_required": True,
        "has_options": False,
    },
    "single_choice": {
        "label": "Pick one",
        "description": "Dropdown list",
        "has_filled_by": True,
        "has_required": True,
        "has_options": True,
    },
    "multiple_choice": {
        "label": "Pick many",
        "description": "Checkboxes",
        "has_filled_by": True,
        "has_required": True,
        "has_options": True,
    },
    "date": {
        "label": "Date",
        "description": "Date picker",
        "has_filled_by": True,
        "has_required": True,
        "has_options": False,
    },
    "number": {
        "label": "Number",
        "description": "Numeric value",
        "has_filled_by": True,
        "has_required": True,
        "has_options": False,
    },
    "section_heading": {
        "label": "Section heading",
        "description": "Title to group questions",
        "has_filled_by": False,
        "has_required": False,
        "has_options": False,
    },
    "help_text": {
        "label": "Help text",
        "description": "Guidance shown to the user",
        "has_filled_by": False,
        "has_required": False,
        "has_options": False,
    },
}

# Legacy values still accepted when reading older form versions
LEGACY_FILLED_BY = {
    "staff": "Staff member (initial form)",
    "requester": "Staff member (initial form)",
    "reviewer": "Reviewer (legacy — treat as first review step)",
}


def normalize_filled_by(value):
    """
    Return a non-empty list of filled_by ids.

    Stored schema may use a string (single owner) or a list (either/or owners).
    """
    if value is None or value == "":
        return ["staff"]
    if isinstance(value, str):
        cleaned = value.strip()
        return [cleaned] if cleaned else ["staff"]
    if isinstance(value, (list, tuple)):
        out = []
        seen = set()
        for item in value:
            if item is None:
                continue
            cleaned = str(item).strip()
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            out.append(cleaned)
        return out or ["staff"]
    return ["staff"]


def serialize_filled_by(value):
    """Store a single id as a string; multiple as a list."""
    ids = normalize_filled_by(value)
    return ids[0] if len(ids) == 1 else ids


def filled_by_choices_for_form(workflow_type):
    """
    Who can fill fields on this form: staff start + each form/review workflow step.

    ``filled_by`` is stored as ``staff``, a workflow step id (e.g. ``rtw_review``,
    ``bm_meeting``), or a list of those for either/or ownership.
    """
    choices = [{"id": "staff", "label": "Staff member (initial form)"}]
    seen = {"staff", "requester"}
    for step in get_workflow_steps(workflow_type) or []:
        stype = step.get("type")
        if stype not in {"form", "review"}:
            continue
        sid = (step.get("id") or "").strip()
        if not sid or sid in seen:
            continue
        # Staff-start form steps are covered by the ``staff`` choice
        if step.get("assignee_mode") == "requester" or sid in {
            "staff_rtw_form",
            "staff_request",
        }:
            continue
        seen.add(sid)
        choices.append({"id": sid, "label": step.get("label") or sid})
    return choices


def allowed_filled_by_ids(workflow_type):
    ids = {c["id"] for c in filled_by_choices_for_form(workflow_type)}
    ids.update(LEGACY_FILLED_BY.keys())
    # Step ids from the workflow (including staff form step) are always valid
    for step in get_workflow_steps(workflow_type) or []:
        sid = (step.get("id") or "").strip()
        if sid:
            ids.add(sid)
    return ids


def staff_filled_by_values(workflow_key):
    """Values that mean 'show on the staff-facing form'."""
    values = {"staff", "requester"}
    for step in get_workflow_steps(workflow_key) or []:
        if step.get("type") != "form":
            continue
        if step.get("assignee_mode") == "requester" or step.get("id") in {
            "staff_rtw_form",
            "staff_request",
        }:
            sid = (step.get("id") or "").strip()
            if sid:
                values.add(sid)
    return values


def step_filled_by_values(workflow_key, step_id):
    """Values that mean 'show on this workflow step's screen'."""
    values = {step_id}
    # Legacy "reviewer" maps to the first review step of the RTW / planned-absence flows
    first_review = None
    for step in get_workflow_steps(workflow_key) or []:
        if step.get("type") == "review":
            first_review = step.get("id")
            break
    if step_id and step_id == first_review:
        values.add("reviewer")
    return values


def filled_by_label(workflow_type, filled_by):
    ids = normalize_filled_by(filled_by)
    labels_by_id = {c["id"]: c["label"] for c in filled_by_choices_for_form(workflow_type)}
    labels = []
    for fid in ids:
        labels.append(labels_by_id.get(fid) or LEGACY_FILLED_BY.get(fid) or fid)
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} or {labels[1]}"
    return ", ".join(labels[:-1]) + f", or {labels[-1]}"


def validate_form_schema(schema, allowed_filled_by=None):
    """Return a list of human-readable validation errors."""
    if not isinstance(schema, list):
        return ["Form must contain a list of fields."]
    if not schema:
        return ["Add at least one field to the form."]

    allowed = set(allowed_filled_by) if allowed_filled_by is not None else {
        "staff",
        "reviewer",
        "requester",
    }
    errors = []
    seen_ids = set()

    for index, field in enumerate(schema, start=1):
        if not isinstance(field, dict):
            errors.append(f"Row {index} is not valid.")
            continue

        field_type = field.get("type", "")
        if field_type not in FIELD_TYPES:
            errors.append(f"Row {index}: unknown field type “{field_type}”.")
            continue

        label = (field.get("label") or "").strip()
        if not label:
            errors.append(f"Row {index}: please enter a label or heading text.")

        meta = FIELD_TYPES[field_type]
        if meta["has_filled_by"]:
            raw = field.get("filled_by")
            if raw is None or raw == "" or (isinstance(raw, (list, tuple)) and not raw):
                errors.append(
                    f"Row {index}: choose who fills in this field "
                    f"(one or more of staff / workflow steps)."
                )
            else:
                for fid in normalize_filled_by(raw):
                    if fid not in allowed:
                        errors.append(
                            f"Row {index}: “{fid}” is not a valid filled-in-by option."
                        )
                        break

        if meta["has_options"]:
            options = field.get("options") or []
            if not options:
                errors.append(f"Row {index}: add at least one choice option.")

        if field_type not in {"section_heading", "help_text"}:
            field_id = (field.get("id") or "").strip()
            if not field_id:
                errors.append(f"Row {index}: field needs an ID.")
            elif field_id in seen_ids:
                errors.append(f"Row {index}: duplicate field ID “{field_id}”.")
            else:
                seen_ids.add(field_id)

    return errors
