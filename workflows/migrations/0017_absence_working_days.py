from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0016_show_prior_answers"),
    ]

    operations = [
        migrations.AddField(
            model_name="arborabsencesnapshot",
            name="working_days",
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=8, null=True
            ),
        ),
        migrations.AddField(
            model_name="arborabsencesnapshot",
            name="working_hours",
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=8, null=True
            ),
        ),
    ]
