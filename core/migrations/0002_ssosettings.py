from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="SSOSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("microsoft_enabled", models.BooleanField(default=False)),
                ("microsoft_client_id", models.CharField(blank=True, default="", max_length=255)),
                ("microsoft_client_secret", models.CharField(blank=True, default="", max_length=500)),
                ("microsoft_tenant_id", models.CharField(blank=True, default="common", max_length=255)),
                ("google_enabled", models.BooleanField(default=False)),
                ("google_client_id", models.CharField(blank=True, default="", max_length=255)),
                ("google_client_secret", models.CharField(blank=True, default="", max_length=500)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "SSO settings"},
        ),
    ]
