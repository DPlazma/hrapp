from django.db import migrations


WAIT_UPGRADES = {
    "wait_manager": {
        "wait_amount": 6,
        "wait_unit": "months",
        "wait_from": "case_start",
    },
    "wait_leader": {
        "wait_amount": 12,
        "wait_unit": "months",
        "wait_from": "case_start",
    },
    "wait_final": {
        "wait_amount": 12,
        "wait_unit": "months",
        "wait_from": "case_start",
    },
}


def upgrade_probation_waits(apps, schema_editor):
    WorkflowDefinition = apps.get_model("workflows", "WorkflowDefinition")
    for wf in WorkflowDefinition.objects.filter(key="probation", is_active=True):
        steps = list(wf.steps or [])
        changed = False
        for step in steps:
            patch = WAIT_UPGRADES.get(step.get("id"))
            if not patch or step.get("type") != "wait":
                continue
            for key, value in patch.items():
                if step.get(key) != value:
                    step[key] = value
                    changed = True
            if "wait_months_key" in step:
                step.pop("wait_months_key", None)
                changed = True
            if "wait_months" in step:
                step.pop("wait_months", None)
                changed = True
        if changed:
            wf.steps = steps
            wf.save(update_fields=["steps"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0014_probation_choose_at_start"),
    ]

    operations = [
        migrations.RunPython(upgrade_probation_waits, noop_reverse),
    ]
