from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("staff", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffprofile",
            name="is_policy_author",
            field=models.BooleanField(
                default=False,
                help_text="Can manage policy templates and the policy library.",
            ),
        ),
    ]
