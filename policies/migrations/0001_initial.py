from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import policies.models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PolicyTemplate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("description", models.TextField(blank=True, default="")),
                ("organisation_name", models.CharField(blank=True, default="West Gate School", max_length=200)),
                (
                    "header_text",
                    models.CharField(
                        blank=True,
                        default="",
                        help_text="Optional line under the organisation name (e.g. Policies & procedures).",
                        max_length=255,
                    ),
                ),
                (
                    "footer_text",
                    models.CharField(
                        blank=True,
                        default="",
                        help_text="Shown at the bottom of published policies using this template.",
                        max_length=255,
                    ),
                ),
                ("logo", models.ImageField(blank=True, null=True, upload_to="policy_templates/logos/")),
                (
                    "default_review_months",
                    models.PositiveSmallIntegerField(
                        default=12,
                        help_text="Suggested review cycle when creating a policy from this template.",
                    ),
                ),
                ("sections", models.JSONField(default=policies.models.default_template_sections)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="policy_templates_created",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["name"],
            },
        ),
    ]
