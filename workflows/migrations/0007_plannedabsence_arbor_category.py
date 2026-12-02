from django.db import migrations, models


def swap_payment_capture_for_arbor_category(apps, schema_editor):
    WorkflowDefinition = apps.get_model("workflows", "WorkflowDefinition")
    for wf in WorkflowDefinition.objects.filter(key="planned_absence"):
        steps = list(wf.steps or [])
        changed = False
        for step in steps:
            sid = step.get("id")
            capture = list(step.get("capture") or [])
            if sid == "bm_review":
                if "payment_type" in capture:
                    capture = [
                        "arbor_category" if c == "payment_type" else c for c in capture
                    ]
                    changed = True
                elif "arbor_category" not in capture:
                    # Insert before cover/comments if present
                    capture = ["arbor_category", *capture]
                    changed = True
                step["capture"] = capture
                notes = step.get("notes") or ""
                if "paid/unpaid" in notes.lower() or "paid / unpaid" in notes.lower():
                    step["notes"] = (
                        "First review — set Arbor absence category and cover, "
                        "then send to Head."
                    )
                    changed = True
            elif sid == "head_approval":
                if "arbor_category" not in capture:
                    capture = ["arbor_category", *capture]
                    step["capture"] = capture
                    changed = True
        if changed:
            wf.steps = steps
            wf.save(update_fields=["steps"])


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("workflows", "0006_ensure_request_evidence_actions"),
    ]

    operations = [
        migrations.AddField(
            model_name="plannedabsencerequest",
            name="arbor_category_id",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Arbor StaffAbsenceCategory id chosen by BM/Head.",
                max_length=50,
            ),
        ),
        migrations.AddField(
            model_name="plannedabsencerequest",
            name="arbor_category_name",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Display name cached when the category was chosen.",
                max_length=255,
            ),
        ),
        migrations.RunPython(swap_payment_capture_for_arbor_category, noop_reverse),
    ]
