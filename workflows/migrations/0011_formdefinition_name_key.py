from django.db import migrations, models


DISPLAY_NAMES = {
    "rtw": "Return to work",
    "planned_absence": "Planned absence request",
    "policy_quiz": "Policy acknowledgement quiz",
}


def populate_name_and_key(apps, schema_editor):
    FormDefinition = apps.get_model("workflows", "FormDefinition")
    for form in FormDefinition.objects.all():
        form.name = DISPLAY_NAMES.get(form.workflow_type, form.workflow_type)
        form.key = form.workflow_type
        form.save(update_fields=["name", "key"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "00010_policy_quiz_form"),
    ]

    operations = [
        migrations.AddField(
            model_name="formdefinition",
            name="key",
            field=models.SlugField(default="", max_length=80),
        ),
        migrations.AddField(
            model_name="formdefinition",
            name="name",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
        migrations.RunPython(populate_name_and_key, noop_reverse),
        migrations.AlterUniqueTogether(
            name="formdefinition",
            unique_together={("key", "version")},
        ),
        migrations.AlterModelOptions(
            name="formdefinition",
            options={"ordering": ["name", "workflow_type", "-version"]},
        ),
    ]
