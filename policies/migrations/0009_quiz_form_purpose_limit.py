from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0012_formdefinition_purpose"),
        ("policies", "0008_quiz_and_history_support"),
    ]

    operations = [
        migrations.AlterField(
            model_name="policy",
            name="quiz_form",
            field=models.ForeignKey(
                blank=True,
                help_text="Optional quiz staff must pass when acknowledging.",
                limit_choices_to={"is_active": True, "purpose__in": ["policy", "both"]},
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="policy_quizzes",
                to="workflows.formdefinition",
            ),
        ),
    ]
