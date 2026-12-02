from django.db import migrations, models
from django.db.models import Q


def backfill_escalated_at(apps, schema_editor):
    ReturnToWorkRecord = apps.get_model("workflows", "ReturnToWorkRecord")
    qs = ReturnToWorkRecord.objects.filter(
        Q(status="escalated") | ~Q(escalation_reason="")
    ).filter(escalated_at__isnull=True)
    for record in qs.iterator():
        record.escalated_at = record.reviewed_at or record.updated_at or record.created_at
        record.save(update_fields=["escalated_at"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0007_plannedabsence_arbor_category"),
    ]

    operations = [
        migrations.AddField(
            model_name="returntoworkrecord",
            name="escalated_at",
            field=models.DateTimeField(
                blank=True,
                help_text="Set when referred to BM; kept after the record is closed.",
                null=True,
            ),
        ),
        migrations.AddIndex(
            model_name="returntoworkrecord",
            index=models.Index(
                fields=["staff_user", "status"],
                name="workflows_r_staff_u_status_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="returntoworkrecord",
            index=models.Index(
                fields=["status", "created_at"],
                name="workflows_r_status_created_idx",
            ),
        ),
        migrations.RunPython(backfill_escalated_at, noop_reverse),
    ]
