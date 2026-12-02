from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("staff", "0004_feature_permissions"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffprofile",
            name="can_manage_probation",
            field=models.BooleanField(
                default=False,
                help_text="Can run probation: HR inbox, start cases, and edit probation details.",
            ),
        ),
        migrations.AlterField(
            model_name="staffprofile",
            name="can_view_staff_records",
            field=models.BooleanField(
                default=False,
                help_text="Can open staff records and reports.",
            ),
        ),
    ]
