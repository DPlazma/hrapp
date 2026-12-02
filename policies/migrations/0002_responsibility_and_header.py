# Generated manually for responsibility_text on PolicyTemplate

from django.db import migrations, models

import policies.models


class Migration(migrations.Migration):

    dependencies = [
        ("policies", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="policytemplate",
            name="responsibility_text",
            field=models.TextField(
                blank=True,
                default=policies.models.DEFAULT_RESPONSIBILITY_TEXT,
                help_text=(
                    "Shown on the front page under the document details table "
                    "(Headteacher / Governing Body responsibilities)."
                ),
            ),
        ),
        migrations.AlterField(
            model_name="policytemplate",
            name="header_text",
            field=models.CharField(
                blank=True,
                default="LEARNING FOR LIFE",
                help_text="Tagline under the logo (e.g. LEARNING FOR LIFE).",
                max_length=255,
            ),
        ),
    ]
