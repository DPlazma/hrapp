from django.db import migrations


# Actions that used to be always shown in code, now driven by the builder.
ENSURE_ACTIONS = {
    ("planned_absence", "bm_review"): ["request_evidence"],
    ("planned_absence", "head_approval"): ["request_evidence"],
}


def ensure_review_actions(apps, schema_editor):
    WorkflowDefinition = apps.get_model("workflows", "WorkflowDefinition")
    for wf in WorkflowDefinition.objects.filter(is_active=True):
        steps = list(wf.steps or [])
        changed = False
        for step in steps:
            extras = ENSURE_ACTIONS.get((wf.key, step.get("id")), [])
            if not extras:
                continue
            actions = list(step.get("actions") or [])
            for action in extras:
                if action not in actions:
                    actions.append(action)
                    changed = True
            step["actions"] = actions
        if changed:
            wf.steps = steps
            wf.save(update_fields=["steps"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0005_plannedabsencerequest_cancelled"),
    ]

    operations = [
        migrations.RunPython(ensure_review_actions, noop_reverse),
    ]
