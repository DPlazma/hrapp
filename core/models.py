from django.db import models
from django.utils import timezone


class SingletonModel(models.Model):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class ArborSettings(SingletonModel):
    base_url = models.URLField(
        blank=True,
        default="",
        help_text="School Arbor URL, e.g. https://your-school.uk.arbor.sc",
    )
    app_username = models.CharField(max_length=255, blank=True, default="")
    api_key = models.CharField(max_length=500, blank=True, default="")
    enabled = models.BooleanField(default=False)
    last_connected = models.DateTimeField(null=True, blank=True)
    # portal absence_type label → Arbor StaffAbsenceCategory id (string)
    absence_category_map = models.JSONField(
        default=dict,
        blank=True,
        help_text="Maps portal absence types to Arbor StaffAbsenceCategory IDs.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Arbor settings"

    def __str__(self):
        return f"Arbor Settings (enabled={self.enabled})"


class EmailSettings(SingletonModel):
    smtp_host = models.CharField(
        max_length=255,
        blank=True,
        default="smtp.office365.com",
    )
    smtp_port = models.PositiveIntegerField(default=587)
    smtp_use_tls = models.BooleanField(default=True)
    smtp_username = models.CharField(max_length=255, blank=True, default="")
    smtp_password = models.CharField(max_length=500, blank=True, default="")
    from_address = models.EmailField(blank=True, default="")
    enabled = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Email settings"

    def __str__(self):
        return f"Email Settings (enabled={self.enabled})"


class NotificationSettings(SingletonModel):
    """
    Per-notification enable/disable and recipients.

    rules shape: {
      "probation_suggestion": {
        "enabled": false,
        "groups": ["hr_admins"],
        "user_ids": [1, 2]
      },
      ...
    }
    """

    rules = models.JSONField(default=dict, blank=True)
    # Only suggest probation for contract starts on/after this date (defaults on first save)
    probation_suggest_from = models.DateField(
        null=True,
        blank=True,
        help_text="Ignore Arbor contract starts before this date when suggesting probation.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Notification settings"

    def __str__(self):
        return "Notification settings"


class PortalSettings(SingletonModel):
    office_phone = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Shown to staff who need to call in sick.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Portal settings"


class SSOSettings(SingletonModel):
    microsoft_enabled = models.BooleanField(default=False)
    microsoft_client_id = models.CharField(max_length=255, blank=True, default="")
    microsoft_client_secret = models.CharField(max_length=500, blank=True, default="")
    microsoft_tenant_id = models.CharField(
        max_length=255,
        blank=True,
        default="common",
        help_text="Your school's Entra tenant ID, or 'common' for multi-tenant.",
    )
    google_enabled = models.BooleanField(default=False)
    google_client_id = models.CharField(max_length=255, blank=True, default="")
    google_client_secret = models.CharField(max_length=500, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "SSO settings"

    def __str__(self):
        providers = []
        if self.microsoft_enabled:
            providers.append("Microsoft")
        if self.google_enabled:
            providers.append("Google")
        return f"SSO ({', '.join(providers) or 'none'})"


class WorkflowRoleConfig(models.Model):
    ROLE_KEYS = [
        ("business_manager", "Business Manager"),
        ("deputy_head", "Deputy Head"),
        ("head_teacher", "Head Teacher"),
        ("rtw_reviewer", "PA / HR reviewer (RTW)"),
    ]

    role_key = models.CharField(max_length=50, choices=ROLE_KEYS, unique=True)
    assigned_user = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_roles",
    )
    backup_user = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_role_backups",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Workflow role"

    def __str__(self):
        return self.get_role_key_display()

    @classmethod
    def get_user_for_role(cls, role_key):
        from workflows.absence_status import pick_covering_user

        try:
            cfg = cls.objects.get(role_key=role_key)
        except cls.DoesNotExist:
            return None
        return pick_covering_user(cfg.assigned_user, cfg.backup_user)


class ArborSyncLog(models.Model):
    DIRECTION_CHOICES = [
        ("read", "Read from Arbor"),
        ("write", "Write to Arbor"),
    ]

    operation = models.CharField(max_length=100)
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES)
    attempted = models.PositiveIntegerField(default=0)
    succeeded = models.PositiveIntegerField(default=0)
    failed = models.PositiveIntegerField(default=0)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.operation} ({self.created_at:%Y-%m-%d %H:%M})"
