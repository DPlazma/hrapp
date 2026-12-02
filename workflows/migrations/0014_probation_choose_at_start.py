from django.db import migrations


def upgrade_probation_steps(apps, schema_editor):
    WorkflowDefinition = apps.get_model("workflows", "WorkflowDefinition")
    upgrades = {
        "manager_review": {
            "assignee_mode": "choose_at_start",
            "start_slot": "line_manager",
            "start_slot_label": "Line manager",
            "notes": "Person is chosen when HR starts probation.",
        },
        "leader_review": {
            "assignee_mode": "choose_at_start",
            "start_slot": "pathway_lead",
            "start_slot_label": "Pathway lead",
            "notes": "Person is chosen when HR starts probation.",
        },
    }
    for wf in WorkflowDefinition.objects.filter(key="probation", is_active=True):
        steps = list(wf.steps or [])
        changed = False
        for step in steps:
            patch = upgrades.get(step.get("id"))
            if not patch:
                continue
            mode = step.get("assignee_mode")
            if mode in ("line_manager", "pathway_lead", "choose_at_start") or (
                step.get("id") in upgrades
            ):
                for key, value in patch.items():
                    if step.get(key) != value:
                        step[key] = value
                        changed = True
        if changed:
            wf.steps = steps
            wf.save(update_fields=["steps"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0013_workflow_cases"),
    ]

    operations = [
        migrations.RunPython(upgrade_probation_steps, noop_reverse),
    ]
