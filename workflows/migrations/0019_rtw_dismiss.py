from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("workflows", "0018_rtw_further_action"),
    ]

    operations = [
        migrations.AddField(
            model_name="returntoworkrecord",
            name="dismiss_reason",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="returntoworkrecord",
            name="dismissed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="returntoworkrecord",
            name="dismissed_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="rtw_dismissals",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="returntoworkrecord",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending_staff", "Waiting for staff"),
                    ("pending_review", "Awaiting PA/HR review"),
                    ("closed", "Closed"),
                    ("escalated", "Referred to Business Manager"),
                    ("further_action", "Further action required"),
                    ("meeting_arranged", "Meeting arranged"),
                    ("dismissed", "Dismissed"),
                ],
                default="pending_staff",
                max_length=20,
            ),
        ),
    ]
