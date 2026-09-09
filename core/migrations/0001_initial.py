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
            name="ArborSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("base_url", models.URLField(blank=True, default="")),
                ("app_username", models.CharField(blank=True, default="", max_length=255)),
                ("api_key", models.CharField(blank=True, default="", max_length=500)),
                ("enabled", models.BooleanField(default=False)),
                ("last_connected", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Arbor settings"},
        ),
        migrations.CreateModel(
            name="EmailSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("smtp_host", models.CharField(blank=True, default="smtp.office365.com", max_length=255)),
                ("smtp_port", models.PositiveIntegerField(default=587)),
                ("smtp_use_tls", models.BooleanField(default=True)),
                ("smtp_username", models.CharField(blank=True, default="", max_length=255)),
                ("smtp_password", models.CharField(blank=True, default="", max_length=500)),
                ("from_address", models.EmailField(blank=True, default="", max_length=254)),
                ("enabled", models.BooleanField(default=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Email settings"},
        ),
        migrations.CreateModel(
            name="PortalSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("office_phone", models.CharField(blank=True, default="", max_length=50)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Portal settings"},
        ),
        migrations.CreateModel(
            name="ArborSyncLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("operation", models.CharField(max_length=100)),
                ("direction", models.CharField(choices=[("read", "Read from Arbor"), ("write", "Write to Arbor")], max_length=10)),
                ("attempted", models.PositiveIntegerField(default=0)),
                ("succeeded", models.PositiveIntegerField(default=0)),
                ("failed", models.PositiveIntegerField(default=0)),
                ("details", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="WorkflowRoleConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role_key", models.CharField(choices=[("business_manager", "Business Manager"), ("deputy_head", "Deputy Head"), ("head_teacher", "Head Teacher"), ("rtw_reviewer", "PA / HR reviewer (RTW)")], max_length=50, unique=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("assigned_user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="workflow_roles", to=settings.AUTH_USER_MODEL)),
                ("backup_user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="workflow_role_backups", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "Workflow role"},
        ),
    ]
