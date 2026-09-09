"""Render form definitions as Django form fields."""

from django import forms


FIELD_TYPE_MAP = {
    "short_text": forms.CharField,
    "long_text": lambda **kw: forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), **kw),
    "yes_no": lambda **kw: forms.ChoiceField(
        choices=[("", "—"), ("yes", "Yes"), ("no", "No")],
        widget=forms.RadioSelect,
        **kw,
    ),
    "single_choice": forms.ChoiceField,
    "multiple_choice": forms.MultipleChoiceField,
    "date": forms.DateField,
    "number": forms.DecimalField,
}


def build_form_from_schema(schema, answers=None, filled_by=None, prefix=""):
    answers = answers or {}
    fields = {}

    for field_def in schema:
        if field_def.get("type") in {"section_heading", "help_text"}:
            continue
        if filled_by and field_def.get("filled_by") != filled_by:
            continue

        field_id = field_def["id"]
        field_type = field_def.get("type", "short_text")
        label = field_def.get("label", field_id)
        required = field_def.get("required", False)

        kwargs = {"label": label, "required": required}
        if field_type == "single_choice":
            kwargs["choices"] = [("", "—")] + [
                (opt, opt) for opt in field_def.get("options", [])
            ]
        elif field_type == "multiple_choice":
            kwargs["choices"] = [(opt, opt) for opt in field_def.get("options", [])]
            kwargs["widget"] = forms.CheckboxSelectMultiple

        factory = FIELD_TYPE_MAP.get(field_type, forms.CharField)
        try:
            fields[field_id] = factory(**kwargs)
        except TypeError:
            fields[field_id] = forms.CharField(label=label, required=required)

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
    for field_def in schema:
        field_type = field_def.get("type", "short_text")
        if field_type == "section_heading":
            yield {"kind": "heading", "text": field_def.get("label", "")}
            continue
        if field_type == "help_text":
            yield {"kind": "help", "text": field_def.get("label", "")}
            continue
        if filled_by and field_def.get("filled_by") != filled_by:
            continue
        if field_type not in FIELD_TYPE_MAP:
            continue
        yield {"kind": "field", "id": field_def["id"]}


def build_bound_form(schema, filled_by=None, data=None):
    """Return a bound form plus ordered layout blocks for templates."""
    form_class = build_form_from_schema(schema, filled_by=filled_by)
    form = form_class(data) if data is not None else form_class()
    blocks = []
    for block in iter_schema_blocks(schema, filled_by=filled_by):
        if block["kind"] == "field":
            block = {**block, "field": form[block["id"]]}
        blocks.append(block)
    return form, blocks
