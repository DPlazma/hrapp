import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("staff", "0002_staffprofile_is_policy_author"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffprofile",
            name="line_manager",
            field=models.ForeignKey(
                blank=True,
                help_text="Line manager for probation and other workflows.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="line_reports",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="staffprofile",
            name="pathway_lead",
            field=models.ForeignKey(
                blank=True,
                help_text="Pathway lead for probation and other workflows.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="pathway_reports",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="staffprofile",
            name="probation_start_date",
            field=models.DateField(
                blank=True,
                help_text="Contract / probation start date used for timed reviews.",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="staffprofile",
            name="probation_track",
            field=models.CharField(
                blank=True,
                choices=[
                    ("6_6", "6 + 6 months (standard)"),
                    ("3_3", "3 + 3 months (final at 12)"),
                ],
                default="6_6",
                help_text="Default probation timing track.",
                max_length=20,
            ),
        ),
    ]
