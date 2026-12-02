from django.db import migrations


# Map legacy filled_by values onto workflow step ids for each form type.
LEGACY_MAP = {
    "rtw": {
        "reviewer": "rtw_review",
        "requester": "staff",
    },
    "planned_absence": {
        "reviewer": "bm_review",
        "requester": "staff",
    },
}


def migrate_filled_by(apps, schema_editor):
    FormDefinition = apps.get_model("workflows", "FormDefinition")
    for form in FormDefinition.objects.all():
        mapping = LEGACY_MAP.get(form.workflow_type) or {}
        schema = list(form.schema or [])
        changed = False
        for field in schema:
            if not isinstance(field, dict):
                continue
            fb = field.get("filled_by")
            if fb in mapping:
                field["filled_by"] = mapping[fb]
                changed = True
        if changed:
            form.schema = schema
            form.save(update_fields=["schema"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0008_rtw_escalated_at"),
    ]

    operations = [
        migrations.RunPython(migrate_filled_by, noop_reverse),
    ]
