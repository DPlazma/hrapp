# Generated manually

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("workflows", "0002_workflowdefinition"),
    ]

    operations = [
        migrations.AddField(
            model_name="plannedabsencerequest",
            name="arbor_sync_error",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="plannedabsencerequest",
            name="evidence_request_message",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="plannedabsencerequest",
            name="evidence_requested_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="plannedabsencerequest",
            name="evidence_requested_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="evidence_requests",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="plannedabsencerequest",
            name="evidence_resume_status",
            field=models.CharField(
                blank=True,
                default="with_bm",
                help_text="Status to return to after staff submit evidence.",
                max_length=20,
            ),
        ),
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
                    ("synced", "Sent to Arbor"),
                    ("sync_failed", "Arbor sync failed"),
                ],
                default="submitted",
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name="AbsenceAttachment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file", models.FileField(upload_to="absence_evidence/%Y/%m/")),
                ("original_name", models.CharField(blank=True, default="", max_length=255)),
                ("note", models.CharField(blank=True, default="", max_length=255)),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
                (
                    "request",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="attachments",
                        to="workflows.plannedabsencerequest",
                    ),
                ),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["uploaded_at"]},
        ),
    ]
