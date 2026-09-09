# Generated manually

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_ssosettings"),
    ]

    operations = [
        migrations.AddField(
            model_name="arborsettings",
            name="absence_category_map",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text="Maps portal absence types to Arbor StaffAbsenceCategory IDs.",
            ),
        ),
    ]
