import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "00010_policy_quiz_form"),
        ("policies", "0007_reminder_timestamps"),
    ]

    operations = [
        migrations.AddField(
            model_name="policy",
            name="quiz_form",
            field=models.ForeignKey(
                blank=True,
                help_text="Optional quiz staff must pass when acknowledging.",
                limit_choices_to={"is_active": True, "workflow_type": "policy_quiz"},
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="policy_quizzes",
                to="workflows.formdefinition",
            ),
        ),
        migrations.AddField(
            model_name="policy",
            name="quiz_pass_percent",
            field=models.PositiveSmallIntegerField(
                default=100,
                help_text="Minimum score (0–100) required to acknowledge when a quiz is set.",
            ),
        ),
        migrations.AddField(
            model_name="policyacknowledgement",
            name="form_submission",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="policy_acknowledgements",
                to="workflows.formsubmission",
            ),
        ),
        migrations.AddField(
            model_name="policyacknowledgement",
            name="score_percent",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
    ]
