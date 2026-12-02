from django.db import migrations, models


def seed_policy_quiz_form(apps, schema_editor):
    FormDefinition = apps.get_model("workflows", "FormDefinition")
    if FormDefinition.objects.filter(workflow_type="policy_quiz").exists():
        return
    FormDefinition.objects.create(
        workflow_type="policy_quiz",
        version=1,
        schema=[
            {
                "id": "read_understood",
                "type": "yes_no",
                "label": "I have read and understood this policy",
                "filled_by": "staff",
                "required": True,
                "correct_answer": "yes",
            }
        ],
        is_active=True,
    )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0009_form_filled_by_steps"),
    ]

    operations = [
        migrations.AlterField(
            model_name="formdefinition",
            name="workflow_type",
            field=models.CharField(
                choices=[
                    ("rtw", "Return to work"),
                    ("planned_absence", "Planned absence request"),
                    ("policy_quiz", "Policy acknowledgement quiz"),
                ],
                max_length=50,
            ),
        ),
        migrations.RunPython(seed_policy_quiz_form, noop_reverse),
    ]
