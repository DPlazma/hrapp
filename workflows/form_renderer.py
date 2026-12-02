"""Render form definitions as Django form fields."""

from django import forms


def _text_input(**kwargs):
    return forms.CharField(
        widget=forms.TextInput(attrs={"class": "form-control"}),
        **kwargs,
    )


def _textarea(**kwargs):
    return forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        **kwargs,
    )


def _yes_no(**kwargs):
    return forms.ChoiceField(
        choices=[("yes", "Yes"), ("no", "No")],
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
        **kwargs,
    )


def _select(**kwargs):
    return forms.ChoiceField(
        widget=forms.Select(attrs={"class": "form-select"}),
        **kwargs,
    )


def _multi_checkbox(**kwargs):
    return forms.MultipleChoiceField(
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        **kwargs,
    )


def _date(**kwargs):
    return forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        **kwargs,
    )


def _number(**kwargs):
    return forms.DecimalField(
        widget=forms.NumberInput(attrs={"class": "form-control"}),
        **kwargs,
    )


FIELD_TYPE_MAP = {
    "short_text": _text_input,
    "long_text": _textarea,
    "yes_no": _yes_no,
    "single_choice": _select,
    "multiple_choice": _multi_checkbox,
    "date": _date,
    "number": _number,
}


def build_form_from_schema(schema, answers=None, filled_by=None, prefix=""):
    answers = answers or {}
    fields = {}
    filled_by_set = _as_filled_by_set(filled_by)

    for field_def in schema:
        if field_def.get("type") in {"section_heading", "help_text"}:
            continue
        if filled_by_set and not _field_matches_filled_by(field_def, filled_by_set):
            continue

        field_id = field_def["id"]
        field_type = field_def.get("type", "short_text")
        label = field_def.get("label", field_id)
        required = field_def.get("required", False)

        kwargs = {"label": label, "required": required}
        if field_type == "single_choice":
            kwargs["choices"] = [("", "Choose…")] + [
                (opt, opt) for opt in field_def.get("options", [])
            ]
        elif field_type == "multiple_choice":
            kwargs["choices"] = [(opt, opt) for opt in field_def.get("options", [])]

        factory = FIELD_TYPE_MAP.get(field_type, _text_input)
        try:
            fields[field_id] = factory(**kwargs)
        except TypeError:
            fields[field_id] = _text_input(label=label, required=required)

        if field_id in answers and answers[field_id]:
            fields[field_id].initial = answers[field_id]

    form_class = type(
        "DynamicForm",
        (forms.Form,),
        fields,
    )
    return form_class


def iter_schema_blocks(schema, filled_by=None):
    """Yield layout blocks (headings, help text, fields) for templates."""
    filled_by_set = _as_filled_by_set(filled_by)
    pending_extras = []  # headings/help immediately before a matching field

    for field_def in schema:
        field_type = field_def.get("type", "short_text")
        if field_type == "section_heading":
            pending_extras.append({"kind": "heading", "text": field_def.get("label", "")})
            continue
        if field_type == "help_text":
            pending_extras.append({"kind": "help", "text": field_def.get("label", "")})
            continue
        if field_type not in FIELD_TYPE_MAP:
            pending_extras = []
            continue
        if filled_by_set and not _field_matches_filled_by(field_def, filled_by_set):
            pending_extras = []
            continue
        for extra in pending_extras:
            yield extra
        pending_extras = []
        yield {
            "kind": "field",
            "id": field_def["id"],
            "field_type": field_type,
        }


def _as_filled_by_set(filled_by):
    if filled_by is None:
        return None
    if isinstance(filled_by, (set, frozenset)):
        return set(filled_by)
    if isinstance(filled_by, (list, tuple)):
        return set(filled_by)
    return {filled_by}


def _field_matches_filled_by(field_def, filled_by_set):
    from workflows.form_schema import normalize_filled_by

    field_owners = set(normalize_filled_by(field_def.get("filled_by")))
    return bool(field_owners & filled_by_set)


def build_bound_form(schema, filled_by=None, data=None, answers=None):
    """Return a bound form plus ordered layout blocks for templates."""
    form_class = build_form_from_schema(
        schema, answers=answers, filled_by=filled_by
    )
    form = form_class(data) if data is not None else form_class()
    blocks = []
    for block in iter_schema_blocks(schema, filled_by=filled_by):
        if block["kind"] == "field":
            block = {**block, "field": form[block["id"]]}
        blocks.append(block)
    return form, blocks


def format_answer_value(value):
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if value in ("yes", "no"):
        return str(value).capitalize()
    if value is None or value == "":
        return "—"
    return value


def answer_rows_from_schema(schema, answers, filled_by=None):
    """
    Build display rows in form-definition order (not JSON key order).

    PostgreSQL jsonb may reorder object keys alphabetically, so we must walk
    the schema instead of answers.items().
    """
    answers = answers or {}
    filled_by_set = _as_filled_by_set(filled_by)
    rows = []
    seen = set()
    from workflows.form_schema import normalize_filled_by, serialize_filled_by

    for field_def in schema or []:
        field_type = field_def.get("type", "short_text")
        if field_type in {"section_heading", "help_text"}:
            continue
        if filled_by_set and not _field_matches_filled_by(field_def, filled_by_set):
            continue
        fid = field_def.get("id")
        if not fid or fid not in answers:
            continue
        seen.add(fid)
        rows.append(
            {
                "id": fid,
                "label": field_def.get("label") or fid,
                "value": format_answer_value(answers.get(fid)),
                "filled_by": serialize_filled_by(
                    field_def.get("filled_by") or "staff"
                ),
                "filled_by_ids": normalize_filled_by(
                    field_def.get("filled_by") or "staff"
                ),
            }
        )
    if filled_by_set is None:
        for key, value in answers.items():
            if key in seen:
                continue
            rows.append(
                {
                    "id": key,
                    "label": key,
                    "value": format_answer_value(value),
                    "filled_by": "",
                }
            )
    return rows


def answer_sections_for_record(schema, answers, workflow_type="rtw"):
    """Group answered fields by filled_by, preserving schema order of first appearance."""
    from workflows.form_schema import (
        filled_by_label,
        normalize_filled_by,
        serialize_filled_by,
    )

    answers = answers or {}
    sections = []
    index_by_fb = {}
    for field_def in schema or []:
        field_type = field_def.get("type", "short_text")
        if field_type in {"section_heading", "help_text"}:
            continue
        fid = field_def.get("id")
        if not fid or fid not in answers:
            continue
        fb_ids = normalize_filled_by(field_def.get("filled_by") or "staff")
        fb_key = tuple(fb_ids)
        if fb_key not in index_by_fb:
            index_by_fb[fb_key] = len(sections)
            sections.append(
                {
                    "filled_by": serialize_filled_by(fb_ids),
                    "filled_by_ids": fb_ids,
                    "label": filled_by_label(workflow_type, fb_ids),
                    "rows": [],
                }
            )
        sections[index_by_fb[fb_key]]["rows"].append(
            {
                "id": fid,
                "label": field_def.get("label") or fid,
                "value": format_answer_value(answers.get(fid)),
            }
        )
    return sections
