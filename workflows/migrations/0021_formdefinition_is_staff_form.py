from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0020_rtw_last_reminded"),
    ]

    operations = [
        migrations.AddField(
            model_name="formdefinition",
            name="is_staff_form",
            field=models.BooleanField(
                default=False,
                help_text="Show on the Staff forms page with a shareable fill link for logged-in staff.",
            ),
        ),
    ]
