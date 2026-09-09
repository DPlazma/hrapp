from django.db.models.signals import post_migrate


def ensure_workflow_roles(sender, **kwargs):
    from core.models import WorkflowRoleConfig

    for role_key, _label in WorkflowRoleConfig.ROLE_KEYS:
        WorkflowRoleConfig.objects.get_or_create(role_key=role_key)
