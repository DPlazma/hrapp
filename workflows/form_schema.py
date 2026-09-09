"""Form builder field types and schema validation."""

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

FILLED_BY_CHOICES = [
    ("staff", "Staff member"),
    ("reviewer", "Reviewer (PA / HR)"),
]


def validate_form_schema(schema):
    """Return a list of human-readable validation errors."""
    if not isinstance(schema, list):
        return ["Form must contain a list of fields."]
    if not schema:
        return ["Add at least one field to the form."]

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
            filled_by = field.get("filled_by")
            if filled_by not in {"staff", "reviewer"}:
                errors.append(f"Row {index}: choose who fills in this field.")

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
