import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import policies.models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("policies", "0002_responsibility_and_header"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="policytemplate",
            name="sections",
        ),
        migrations.CreateModel(
            name="Policy",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=255)),
                ("subtitle", models.CharField(blank=True, default="", max_length=255)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("published", "Published"),
                            ("retired", "Retired"),
                        ],
                        default="draft",
                        max_length=20,
                    ),
                ),
                ("version", models.CharField(blank=True, default="1.0", max_length=20)),
                ("approver", models.CharField(blank=True, default="", max_length=120)),
                ("approved_date", models.CharField(blank=True, default="", max_length=60)),
                ("ratified_by", models.CharField(blank=True, default="", max_length=120)),
                ("ratified_date", models.CharField(blank=True, default="", max_length=60)),
                ("reviewer", models.CharField(blank=True, default="", max_length=120)),
                ("review_date", models.CharField(blank=True, default="", max_length=60)),
                ("review_frequency", models.CharField(blank=True, default="Annually", max_length=60)),
                (
                    "document_status",
                    models.CharField(
                        blank=True,
                        default="Statutory",
                        help_text="Shown on the front-page details table (e.g. Statutory).",
                        max_length=60,
                    ),
                ),
                ("next_review_date", models.CharField(blank=True, default="", max_length=60)),
                ("on_website", models.CharField(blank=True, default="Yes", max_length=20)),
                ("body_blocks", models.JSONField(default=policies.models.empty_body_blocks)),
                ("history_entries", models.JSONField(blank=True, default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="policies_created",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "template",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="policies",
                        to="policies.policytemplate",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="policies_updated",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name_plural": "policies",
                "ordering": ["title"],
            },
        ),
    ]
