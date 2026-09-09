from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FormDefinition",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("workflow_type", models.CharField(choices=[("rtw", "Return to work"), ("planned_absence", "Planned absence request")], max_length=50)),
                ("version", models.PositiveIntegerField(default=1)),
                ("schema", models.JSONField(default=list)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["workflow_type", "-version"], "unique_together": {("workflow_type", "version")}},
        ),
        migrations.CreateModel(
            name="FormSubmission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("answers", models.JSONField(default=dict)),
                ("submitted_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("form_definition", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="submissions", to="workflows.formdefinition")),
                ("submitted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="ArborAbsenceSnapshot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("arbor_id", models.CharField(max_length=50, unique=True)),
                ("staff_arbor_id", models.CharField(blank=True, default="", max_length=50)),
                ("staff_name", models.CharField(blank=True, default="", max_length=255)),
                ("start_datetime", models.DateTimeField(blank=True, null=True)),
                ("end_datetime", models.DateTimeField(blank=True, null=True)),
                ("category", models.CharField(blank=True, default="", max_length=255)),
                ("sickness_category", models.CharField(blank=True, default="", max_length=255)),
                ("raw_data", models.JSONField(blank=True, default=dict)),
                ("last_seen_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="PlannedAbsenceRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("start_date", models.DateField()),
                ("end_date", models.DateField()),
                ("absence_type", models.CharField(max_length=100)),
                ("reason", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("submitted", "Submitted"), ("with_bm", "With Business Manager"), ("with_head", "With Head Teacher"), ("approved", "Approved"), ("declined", "Declined"), ("synced", "Sent to Arbor"), ("sync_failed", "Arbor sync failed")], default="submitted", max_length=20)),
                ("payment_type", models.CharField(blank=True, choices=[("", "Not set"), ("paid", "Paid"), ("unpaid", "Unpaid")], default="", max_length=10)),
                ("cover_required", models.BooleanField(blank=True, null=True)),
                ("bm_comments", models.TextField(blank=True)),
                ("head_comments", models.TextField(blank=True)),
                ("arbor_absence_id", models.CharField(blank=True, default="", max_length=50)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("form_submission", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="workflows.formsubmission")),
                ("requester", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="absence_requests", to=settings.AUTH_USER_MODEL)),
                ("reviewed_by_bm", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="bm_absence_reviews", to=settings.AUTH_USER_MODEL)),
                ("reviewed_by_head", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="head_absence_reviews", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="ReturnToWorkRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("pending_staff", "Waiting for staff"), ("pending_review", "Awaiting PA/HR review"), ("closed", "Closed"), ("escalated", "Referred to Business Manager"), ("meeting_arranged", "Meeting arranged")], default="pending_staff", max_length=20)),
                ("reviewer_notes", models.TextField(blank=True)),
                ("escalation_reason", models.TextField(blank=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("absence_snapshot", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="rtw_records", to="workflows.arborabsencesnapshot")),
                ("form_submission", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="workflows.formsubmission")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="rtw_reviews", to=settings.AUTH_USER_MODEL)),
                ("staff_user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="rtw_records", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
