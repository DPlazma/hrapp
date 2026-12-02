from django.db import migrations, models


def grant_existing_area_access(apps, schema_editor):
    """Keep the chase list and staff records for people already named on those steps.

    Portal admin no longer implies those areas, so this copies the old
    reviewer-based access onto the new switches. It does not grant them
    to every staff account.
    """
    StaffProfile = apps.get_model("staff", "StaffProfile")
    WorkflowDefinition = apps.get_model("workflows", "WorkflowDefinition")
    WorkflowRoleConfig = apps.get_model("core", "WorkflowRoleConfig")

    rtw_ids = set()
    staff_ids = set()
    for role in WorkflowRoleConfig.objects.all():
        ids = {role.assigned_user_id, role.backup_user_id} - {None}
        if role.role_key == "rtw_reviewer":
            rtw_ids |= ids
            staff_ids |= ids
        elif role.role_key in {"business_manager", "deputy_head"}:
            staff_ids |= ids

    area_for_step = {
        ("planned_absence", "bm_review"): "staff",
        ("rtw", "rtw_review"): "both",
        ("rtw", "bm_meeting"): "staff",
    }
    for workflow in WorkflowDefinition.objects.filter(is_active=True):
        for step in workflow.steps or []:
            if not isinstance(step, dict):
                continue
            area = area_for_step.get((workflow.key, step.get("id")))
            if not area:
                continue
            ids = {step.get("assignee_user_id"), step.get("backup_user_id")} - {None}
            if area in {"staff", "both"}:
                staff_ids |= ids
            if area == "both":
                rtw_ids |= ids

    def grant(user_ids, field):
        for user_id in user_ids:
            profile, _created = StaffProfile.objects.get_or_create(user_id=user_id)
            if not getattr(profile, field):
                setattr(profile, field, True)
                profile.save(update_fields=[field])

    grant(rtw_ids, "can_manage_rtw")
    grant(staff_ids, "can_view_staff_records")


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0004_notification_settings"),
        ("workflows", "0020_rtw_last_reminded"),
        ("staff", "0003_probation_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffprofile",
            name="can_manage_absence",
            field=models.BooleanField(
                default=False,
                help_text="Can open and act on other people's planned absence requests.",
            ),
        ),
        migrations.AddField(
            model_name="staffprofile",
            name="can_manage_rtw",
            field=models.BooleanField(
                default=False,
                help_text="Can use the return-to-work chase list, reminders, and dismissals.",
            ),
        ),
        migrations.AddField(
            model_name="staffprofile",
            name="can_view_staff_records",
            field=models.BooleanField(
                default=False,
                help_text="Can open staff records, reports, and workflow cases.",
            ),
        ),
        migrations.RunPython(grant_existing_area_access, migrations.RunPython.noop),
    ]
