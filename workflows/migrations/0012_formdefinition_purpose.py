from django.db import migrations, models


def populate_purpose(apps, schema_editor):
    FormDefinition = apps.get_model("workflows", "FormDefinition")
    for form in FormDefinition.objects.all():
        if form.workflow_type == "policy_quiz":
            form.purpose = "policy"
        else:
            form.purpose = "workflow"
        form.save(update_fields=["purpose"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0011_formdefinition_name_key"),
    ]

    operations = [
        migrations.AddField(
            model_name="formdefinition",
            name="purpose",
            field=models.CharField(
                choices=[
                    ("policy", "Policy"),
                    ("workflow", "Workflow"),
                    ("both", "Both"),
                ],
                default="policy",
                help_text="Where this form can be used: policies, workflows, or both.",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="formdefinition",
            name="workflow_type",
            field=models.CharField(
                choices=[
                    ("rtw", "Return to work"),
                    ("planned_absence", "Planned absence request"),
                    ("policy_quiz", "Policy acknowledgement quiz"),
                    ("custom", "Custom form"),
                ],
                max_length=50,
            ),
        ),
        migrations.RunPython(populate_purpose, noop_reverse),
    ]
