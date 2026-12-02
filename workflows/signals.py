DEFAULT_RTW_FORM = [
    {
        "id": "feeling_ok",
        "type": "yes_no",
        "label": "Do you feel well enough to be back at work?",
        "filled_by": "staff",
        "required": True,
    },
    {
        "id": "gp_visit",
        "type": "yes_no",
        "label": "Did you see a GP during this absence?",
        "filled_by": "staff",
        "required": False,
    },
    {
        "id": "gp_fit_note",
        "type": "yes_no",
        "label": "Do you have a fit note to share?",
        "filled_by": "staff",
        "required": False,
    },
    {
        "id": "additional_info",
        "type": "long_text",
        "label": "Anything else we should know?",
        "filled_by": "staff",
        "required": False,
    },
    {
        "id": "reviewer_notes",
        "type": "long_text",
        "label": "Reviewer notes",
        "filled_by": "rtw_review",
        "required": False,
    },
    {
        "id": "escalation_reason",
        "type": "long_text",
        "label": "Reason for referring to Business Manager",
        "filled_by": "rtw_review",
        "required": False,
    },
]

DEFAULT_PLANNED_ABSENCE_FORM = [
    {
        "id": "reason_detail",
        "type": "long_text",
        "label": "Please tell us a bit more about why you need this time off",
        "filled_by": "staff",
        "required": True,
    },
]


DEFAULT_POLICY_QUIZ_FORM = [
    {
        "id": "read_understood",
        "type": "yes_no",
        "label": "I have read and understood this policy",
        "filled_by": "staff",
        "required": True,
        "correct_answer": "yes",
    },
]

DEFAULT_CUSTOM_FORM = [
    {
        "id": "notes",
        "type": "long_text",
        "label": "Notes",
        "filled_by": "staff",
        "required": False,
    },
]


def ensure_default_forms(sender, **kwargs):
    from workflows.models import FormDefinition
    from workflows.probation import (
        DEFAULT_PROBATION_LEADER_FORM,
        DEFAULT_PROBATION_MANAGER_FORM,
    )

    defaults = [
        ("rtw", "Return to work", "workflow", "rtw", DEFAULT_RTW_FORM),
        (
            "planned_absence",
            "Planned absence request",
            "workflow",
            "planned_absence",
            DEFAULT_PLANNED_ABSENCE_FORM,
        ),
        (
            "policy_quiz",
            "Policy acknowledgement quiz",
            "policy",
            "policy_quiz",
            DEFAULT_POLICY_QUIZ_FORM,
        ),
        (
            "probation_manager",
            "Probation — line manager review",
            "workflow",
            "custom",
            DEFAULT_PROBATION_MANAGER_FORM,
        ),
        (
            "probation_leader",
            "Probation — pathway lead review",
            "workflow",
            "custom",
            DEFAULT_PROBATION_LEADER_FORM,
        ),
    ]
    for key, name, purpose, workflow_type, schema in defaults:
        if not FormDefinition.objects.filter(key=key).exists():
            FormDefinition.objects.create(
                key=key,
                name=name,
                purpose=purpose,
                workflow_type=workflow_type,
                version=1,
                schema=schema,
                is_active=True,
            )


def ensure_default_workflows(sender, **kwargs):
    from copy import deepcopy

    from workflows.models import WorkflowDefinition
    from workflows.workflow_schema import DEFAULT_WORKFLOWS, apply_legacy_role_assignees

    existing_keys = set(
        WorkflowDefinition.objects.values_list("key", flat=True).distinct()
    )
    pending = {
        wf["key"]: deepcopy(wf["steps"])
        for wf in DEFAULT_WORKFLOWS
        if wf["key"] not in existing_keys
    }
    if not pending:
        return

    pending = apply_legacy_role_assignees(pending)
    for wf in DEFAULT_WORKFLOWS:
        if wf["key"] not in pending:
            continue
        WorkflowDefinition.objects.create(
            key=wf["key"],
            name=wf["name"],
            description=wf["description"],
            trigger=wf["trigger"],
            form_key=wf["form_key"],
            version=1,
            steps=pending[wf["key"]],
            is_active=True,
        )
