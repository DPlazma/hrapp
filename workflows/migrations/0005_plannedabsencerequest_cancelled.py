from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0004_plannedabsence_datetimes"),
    ]

    operations = [
        migrations.AlterField(
            model_name="plannedabsencerequest",
            name="status",
            field=models.CharField(
                choices=[
                    ("submitted", "Submitted"),
                    ("with_bm", "With Business Manager"),
                    ("awaiting_evidence", "Awaiting evidence from staff"),
                    ("with_head", "With Head Teacher"),
                    ("approved", "Approved"),
                    ("declined", "Declined"),
                    ("cancelled", "Cancelled"),
                    ("synced", "Sent to Arbor"),
                    ("sync_failed", "Arbor sync failed"),
                ],
                default="submitted",
                max_length=20,
            ),
        ),
    ]
