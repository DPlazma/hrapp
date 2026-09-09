# Generated manually

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0003_absenceattachment_evidence"),
    ]

    operations = [
        migrations.AlterField(
            model_name="plannedabsencerequest",
            name="start_date",
            field=models.DateTimeField(),
        ),
        migrations.AlterField(
            model_name="plannedabsencerequest",
            name="end_date",
            field=models.DateTimeField(),
        ),
    ]
