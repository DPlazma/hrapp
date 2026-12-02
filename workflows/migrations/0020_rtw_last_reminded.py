from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0019_rtw_dismiss"),
    ]

    operations = [
        migrations.AddField(
            model_name="returntoworkrecord",
            name="last_reminded_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="returntoworkrecord",
            name="reminder_count",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
