# Generated manually for reminder timestamps

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("policies", "0006_policy_owners"),
    ]

    operations = [
        migrations.AddField(
            model_name="policy",
            name="review_last_reminded_at",
            field=models.DateTimeField(
                blank=True,
                help_text="Last time owners were emailed about an approaching review.",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="policyassignment",
            name="ack_last_reminded_at",
            field=models.DateTimeField(
                blank=True,
                help_text="Last time this assignee was emailed about an outstanding acknowledgement.",
                null=True,
            ),
        ),
    ]
