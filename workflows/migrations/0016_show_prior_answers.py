from django.db import migrations


def upgrade_head_prior(apps, schema_editor):
    WorkflowDefinition = apps.get_model("workflows", "WorkflowDefinition")
    for wf in WorkflowDefinition.objects.filter(key="probation", is_active=True):
        steps = list(wf.steps or [])
        changed = False
        for step in steps:
            if step.get("id") != "head_final":
                continue
            if step.get("show_prior") != "all":
                step["show_prior"] = "all"
                changed = True
            if step.get("show_prior_answers") is not True:
                step["show_prior_answers"] = True
                changed = True
            if step.get("show_prior_decisions") is not True:
                step["show_prior_decisions"] = True
                changed = True
            if "show_prior_step_ids" not in step:
                step["show_prior_step_ids"] = []
                changed = True
        if changed:
            wf.steps = steps
            wf.save(update_fields=["steps"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0015_standard_wait_timing"),
    ]

    operations = [
        migrations.RunPython(upgrade_head_prior, noop_reverse),
    ]
