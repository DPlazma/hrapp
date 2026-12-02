import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def seed_probation_assets(apps, schema_editor):
    FormDefinition = apps.get_model("workflows", "FormDefinition")
    WorkflowDefinition = apps.get_model("workflows", "WorkflowDefinition")

    manager_schema = [
        {
            "id": "overall_progress",
            "type": "single_choice",
            "label": "Overall progress so far",
            "filled_by": "staff",
            "required": True,
            "options": [
                "Exceeding expectations",
                "Meeting expectations",
                "Needs support",
            ],
        },
        {
            "id": "strengths",
            "type": "long_text",
            "label": "Key strengths",
            "filled_by": "staff",
            "required": True,
        },
        {
            "id": "development",
            "type": "long_text",
            "label": "Areas for development / support",
            "filled_by": "staff",
            "required": True,
        },
        {
            "id": "recommend_continue",
            "type": "yes_no",
            "label": "Recommend continuing probation as planned?",
            "filled_by": "staff",
            "required": True,
        },
    ]
    leader_schema = [
        {
            "id": "overall_assessment",
            "type": "single_choice",
            "label": "Overall assessment",
            "filled_by": "staff",
            "required": True,
            "options": [
                "Exceeding expectations",
                "Meeting expectations",
                "Needs support",
            ],
        },
        {
            "id": "evidence",
            "type": "long_text",
            "label": "Evidence and comments",
            "filled_by": "staff",
            "required": True,
        },
        {
            "id": "ready_for_final",
            "type": "yes_no",
            "label": "Ready for final probation meeting with Head?",
            "filled_by": "staff",
            "required": True,
        },
    ]

    if not FormDefinition.objects.filter(key="probation_manager").exists():
        FormDefinition.objects.create(
            key="probation_manager",
            name="Probation — line manager review",
            purpose="workflow",
            workflow_type="custom",
            version=1,
            schema=manager_schema,
            is_active=True,
        )
    if not FormDefinition.objects.filter(key="probation_leader").exists():
        FormDefinition.objects.create(
            key="probation_leader",
            name="Probation — pathway lead review",
            purpose="workflow",
            workflow_type="custom",
            version=1,
            schema=leader_schema,
            is_active=True,
        )

    if not WorkflowDefinition.objects.filter(key="probation").exists():
        steps = [
            {
                "id": "wait_manager",
                "type": "wait",
                "label": "Wait until mid-probation review",
                "wait_months_key": "manager_months",
                "assignee_mode": "user",
                "assignee_user_id": None,
                "backup_user_id": None,
                "form_key": "",
                "actions": [],
                "capture": [],
                "notes": "",
            },
            {
                "id": "manager_review",
                "type": "form",
                "label": "Line manager probation review",
                "assignee_mode": "line_manager",
                "assignee_user_id": None,
                "backup_user_id": None,
                "form_key": "probation_manager",
                "actions": [],
                "capture": [],
                "notes": "Completed by the staff member's line manager.",
            },
            {
                "id": "wait_leader",
                "type": "wait",
                "label": "Wait until pathway lead review",
                "wait_months_key": "leader_months",
                "assignee_mode": "user",
                "assignee_user_id": None,
                "backup_user_id": None,
                "form_key": "",
                "actions": [],
                "capture": [],
                "notes": "",
            },
            {
                "id": "leader_review",
                "type": "form",
                "label": "Pathway lead probation review",
                "assignee_mode": "pathway_lead",
                "assignee_user_id": None,
                "backup_user_id": None,
                "form_key": "probation_leader",
                "actions": [],
                "capture": [],
                "notes": "Second review before the final Head meeting.",
            },
            {
                "id": "wait_final",
                "type": "wait",
                "label": "Wait until final probation meeting",
                "wait_months_key": "final_months",
                "assignee_mode": "user",
                "assignee_user_id": None,
                "backup_user_id": None,
                "form_key": "",
                "actions": [],
                "capture": [],
                "notes": "",
            },
            {
                "id": "head_final",
                "type": "review",
                "label": "Head Teacher final probation meeting",
                "assignee_mode": "role",
                "assignee_role": "head_teacher",
                "assignee_user_id": None,
                "backup_user_id": None,
                "form_key": "",
                "actions": ["approve", "decline"],
                "capture": ["comments"],
                "notes": "Head sees both earlier forms, then signs off.",
            },
            {
                "id": "close",
                "type": "close",
                "label": "Close probation",
                "assignee_mode": "user",
                "assignee_user_id": None,
                "backup_user_id": None,
                "form_key": "",
                "actions": [],
                "capture": [],
                "notes": "",
            },
        ]
        WorkflowDefinition.objects.create(
            key="probation",
            name="Probation",
            description=(
                "Timed probation: line manager review → pathway lead review → "
                "Head Teacher final meeting"
            ),
            trigger="manual",
            form_key="",
            version=1,
            steps=steps,
            is_active=True,
        )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("workflows", "0012_formdefinition_purpose"),
    ]

    operations = [
        migrations.AlterField(
            model_name="formdefinition",
            name="workflow_type",
            field=models.CharField(
                choices=[
                    ("rtw", "Return to work"),
                    ("planned_absence", "Planned absence request"),
                    ("policy_quiz", "Policy acknowledgement quiz"),
                    ("custom", "Custom form"),
                ],
                max_length=50,
            ),
        ),
        migrations.CreateModel(
            name="WorkflowCase",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("workflow_key", models.SlugField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("open", "Open"),
                            ("completed", "Completed"),
                            ("cancelled", "Cancelled"),
                        ],
                        default="open",
                        max_length=20,
                    ),
                ),
                (
                    "start_date",
                    models.DateField(
                        help_text="Anchor date for timed waits (usually contract / probation start)."
                    ),
                ),
                ("track", models.CharField(blank=True, default="", max_length=20)),
                ("outcome", models.CharField(blank=True, default="", max_length=40)),
                ("outcome_notes", models.TextField(blank=True, default="")),
                (
                    "current_step_id",
                    models.CharField(blank=True, default="", max_length=80),
                ),
                ("meta", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="workflow_cases_started",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "subject_user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="workflow_cases",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "workflow_definition",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="cases",
                        to="workflows.workflowdefinition",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="WorkflowStepInstance",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("step_id", models.CharField(max_length=80)),
                ("step_type", models.CharField(max_length=30)),
                ("label", models.CharField(max_length=200)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("waiting", "Waiting"),
                            ("active", "Active"),
                            ("completed", "Completed"),
                            ("skipped", "Skipped"),
                        ],
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("due_at", models.DateTimeField(blank=True, null=True)),
                ("activated_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("form_key", models.CharField(blank=True, default="", max_length=50)),
                ("notes", models.TextField(blank=True, default="")),
                ("last_reminded_at", models.DateTimeField(blank=True, null=True)),
                ("config", models.JSONField(blank=True, default=dict)),
                (
                    "assignee",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="workflow_step_assignments",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "case",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="steps",
                        to="workflows.workflowcase",
                    ),
                ),
                (
                    "completed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="workflow_steps_completed",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "form_submission",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="workflow_steps",
                        to="workflows.formsubmission",
                    ),
                ),
            ],
            options={
                "ordering": ["sort_order", "id"],
                "unique_together": {("case", "step_id")},
            },
        ),
        migrations.CreateModel(
            name="WorkflowStartSuggestion",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("workflow_key", models.SlugField(default="probation")),
                ("suggested_start_date", models.DateField(blank=True, null=True)),
                ("source", models.CharField(default="arbor_contract", max_length=40)),
                ("source_ref", models.CharField(blank=True, default="", max_length=100)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("started", "Started"),
                            ("dismissed", "Dismissed"),
                        ],
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("detail", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                (
                    "resolved_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="workflow_suggestions_resolved",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "resulting_case",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="start_suggestions",
                        to="workflows.workflowcase",
                    ),
                ),
                (
                    "subject_user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="workflow_start_suggestions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddIndex(
            model_name="workflowcase",
            index=models.Index(
                fields=["workflow_key", "status"],
                name="workflows_w_workflo_7a1c2d_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="workflowcase",
            index=models.Index(
                fields=["subject_user", "status"],
                name="workflows_w_subject_8b2e3f_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="workflowstepinstance",
            index=models.Index(
                fields=["status", "due_at"],
                name="workflows_w_status_9c3d4e_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="workflowstepinstance",
            index=models.Index(
                fields=["assignee", "status"],
                name="workflows_w_assigne_0d4e5f_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="workflowstartsuggestion",
            index=models.Index(
                fields=["status", "workflow_key"],
                name="workflows_w_status_1e5f6a_idx",
            ),
        ),
        migrations.RunPython(seed_probation_assets, noop_reverse),
    ]
