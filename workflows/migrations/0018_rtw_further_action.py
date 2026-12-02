from django.db import migrations, models


def upgrade_bm_further_action(apps, schema_editor):
    WorkflowDefinition = apps.get_model("workflows", "WorkflowDefinition")
    for wf in WorkflowDefinition.objects.filter(key="rtw", is_active=True):
        steps = list(wf.steps or [])
        changed = False
        for step in steps:
            if step.get("id") != "bm_meeting":
                continue
            actions = list(step.get("actions") or [])
            if "further_action" not in actions:
                if "close" in actions:
                    idx = actions.index("close") + 1
                    actions.insert(idx, "further_action")
                else:
                    actions.append("further_action")
                step["actions"] = actions
                changed = True
            notes = step.get("notes") or ""
            if "further action" not in notes.lower():
                step["notes"] = (
                    "Only used when PA/HR escalates. Close or flag for further action."
                )
                changed = True
        if changed:
            wf.steps = steps
            wf.save(update_fields=["steps"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0017_absence_working_days"),
    ]

    operations = [
        migrations.AlterField(
            model_name="returntoworkrecord",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending_staff", "Waiting for staff"),
                    ("pending_review", "Awaiting PA/HR review"),
                    ("closed", "Closed"),
                    ("escalated", "Referred to Business Manager"),
                    ("further_action", "Further action required"),
                    ("meeting_arranged", "Meeting arranged"),
                ],
                default="pending_staff",
                max_length=20,
            ),
        ),
        migrations.RunPython(upgrade_bm_further_action, noop_reverse),
    ]
