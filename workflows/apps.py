from django.apps import AppConfig


class WorkflowsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "workflows"

    def ready(self):
        from django.db.models.signals import post_migrate

        from workflows.signals import ensure_default_forms, ensure_default_workflows

        post_migrate.connect(ensure_default_forms, sender=self)
        post_migrate.connect(ensure_default_workflows, sender=self)
