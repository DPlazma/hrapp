from django.db import migrations, models
from django.utils import timezone


def seed_notification_settings(apps, schema_editor):
    NotificationSettings = apps.get_model("core", "NotificationSettings")
    today = timezone.localdate()
    obj, _ = NotificationSettings.objects.get_or_create(pk=1)
    # Probation suggestion emails OFF by default; only future contracts
    rules = obj.rules if isinstance(obj.rules, dict) else {}
    rules["probation_suggestion"] = {
        "enabled": False,
        "groups": ["hr_admins"],
        "user_ids": [],
    }
    obj.rules = rules
    if not obj.probation_suggest_from:
        obj.probation_suggest_from = today
    obj.save()


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_arborsettings_absence_category_map"),
    ]

    operations = [
        migrations.CreateModel(
            name="NotificationSettings",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("rules", models.JSONField(blank=True, default=dict)),
                (
                    "probation_suggest_from",
                    models.DateField(
                        blank=True,
                        help_text="Ignore Arbor contract starts before this date when suggesting probation.",
                        null=True,
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Notification settings",
            },
        ),
        migrations.RunPython(seed_notification_settings, noop_reverse),
    ]
