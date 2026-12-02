from django.conf import settings
from django.db import migrations, models


def backfill_owners(apps, schema_editor):
    Policy = apps.get_model("policies", "Policy")
    for policy in Policy.objects.all():
        if policy.created_by_id:
            policy.owners.add(policy.created_by_id)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("policies", "0005_assignment_acknowledgement"),
    ]

    operations = [
        migrations.AddField(
            model_name="policy",
            name="owners",
            field=models.ManyToManyField(
                blank=True,
                help_text="Authors responsible for maintaining and reviewing this policy.",
                related_name="owned_policies",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(backfill_owners, noop_reverse),
    ]
