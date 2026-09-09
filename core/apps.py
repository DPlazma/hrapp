from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        from django.db.models.signals import post_migrate

        from core.signals import ensure_workflow_roles

        post_migrate.connect(ensure_workflow_roles, sender=self)

        # Return Entra employeeId (e.g. Stf_520) for Arbor staff matching — see adapters.py
        try:
            from allauth.socialaccount.providers.microsoft.views import (
                MicrosoftGraphOAuth2Adapter,
            )
        except ImportError:
            return

        extra_fields = ("employeeId",)
        current = MicrosoftGraphOAuth2Adapter.user_properties
        if any(f not in current for f in extra_fields):
            MicrosoftGraphOAuth2Adapter.user_properties = tuple(current) + tuple(
                f for f in extra_fields if f not in current
            )
            MicrosoftGraphOAuth2Adapter.profile_url_params = {
                "$select": ",".join(MicrosoftGraphOAuth2Adapter.user_properties)
            }
