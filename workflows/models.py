from django.db import models
from django.utils import timezone


class WorkflowDefinition(models.Model):
    """Versioned, editable workflow: trigger → ordered steps with assignees."""

    key = models.SlugField(max_length=50)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    trigger = models.CharField(max_length=50)
    form_key = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Links to FormDefinition.workflow_type when the trigger uses a form.",
    )
    version = models.PositiveIntegerField(default=1)
    steps = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_definitions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "-version"]
        unique_together = ["key", "version"]

    def __str__(self):
        return f"{self.name} v{self.version}"

    @classmethod
    def get_active(cls, key):
        return (
            cls.objects.filter(key=key, is_active=True)
            .order_by("-version")
            .first()
        )


class FormDefinition(models.Model):
    WORKFLOW_TYPES = [
        ("rtw", "Return to work"),
        ("planned_absence", "Planned absence request"),
    ]

    workflow_type = models.CharField(max_length=50, choices=WORKFLOW_TYPES)
    version = models.PositiveIntegerField(default=1)
    schema = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["workflow_type", "-version"]
        unique_together = ["workflow_type", "version"]

    def __str__(self):
        return f"{self.get_workflow_type_display()} v{self.version}"

    @classmethod
    def get_active(cls, workflow_type):
        return (
            cls.objects.filter(workflow_type=workflow_type, is_active=True)
            .order_by("-version")
            .first()
        )


class FormSubmission(models.Model):
    form_definition = models.ForeignKey(
        FormDefinition,
        on_delete=models.PROTECT,
        related_name="submissions",
    )
    answers = models.JSONField(default=dict)
    submitted_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    submitted_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"Submission {self.pk} ({self.form_definition})"


class PlannedAbsenceRequest(models.Model):
    STATUS_CHOICES = [
        ("submitted", "Submitted"),
        ("with_bm", "With Business Manager"),
        ("awaiting_evidence", "Awaiting evidence from staff"),
        ("with_head", "With Head Teacher"),
        ("approved", "Approved"),
        ("declined", "Declined"),
        ("cancelled", "Cancelled"),
        ("synced", "Sent to Arbor"),
        ("sync_failed", "Arbor sync failed"),
    ]

    # Staff can withdraw before Head writes to Arbor.
    CANCELABLE_STATUSES = frozenset(
        {"submitted", "with_bm", "awaiting_evidence", "with_head"}
    )

    PAYMENT_CHOICES = [
        ("", "Not set"),
        ("paid", "Paid"),
        ("unpaid", "Unpaid"),
    ]

    requester = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        related_name="absence_requests",
    )
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    absence_type = models.CharField(max_length=100)
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="submitted")
    payment_type = models.CharField(max_length=10, choices=PAYMENT_CHOICES, blank=True, default="")
    cover_required = models.BooleanField(null=True, blank=True)
    bm_comments = models.TextField(blank=True)
    head_comments = models.TextField(blank=True)
    reviewed_by_bm = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bm_absence_reviews",
    )
    reviewed_by_head = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="head_absence_reviews",
    )
    form_submission = models.OneToOneField(
        FormSubmission,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    arbor_absence_id = models.CharField(max_length=50, blank=True, default="")
    arbor_sync_error = models.TextField(blank=True, default="")
    evidence_request_message = models.TextField(blank=True, default="")
    evidence_requested_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="evidence_requests",
    )
    evidence_requested_at = models.DateTimeField(null=True, blank=True)
    evidence_resume_status = models.CharField(
        max_length=20,
        blank=True,
        default="with_bm",
        help_text="Status to return to after staff submit evidence.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.requester} {self.start_date}–{self.end_date}"

    def period_display(self):
        """Human-readable start–end with times."""
        if not self.start_date or not self.end_date:
            return "—"
        same_day = self.start_date.date() == self.end_date.date()
        if same_day:
            return (
                f"{self.start_date:%d %b %Y}, "
                f"{self.start_date:%H:%M} – {self.end_date:%H:%M}"
            )
        return (
            f"{self.start_date:%d %b %Y %H:%M} – "
            f"{self.end_date:%d %b %Y %H:%M}"
        )

    def can_be_cancelled_by(self, user):
        if not user or not user.is_authenticated:
            return False
        if self.requester_id != user.id and not user.is_staff:
            return False
        return self.status in self.CANCELABLE_STATUSES


class AbsenceAttachment(models.Model):
    """Evidence / supporting documents on a planned absence request."""

    request = models.ForeignKey(
        PlannedAbsenceRequest,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file = models.FileField(upload_to="absence_evidence/%Y/%m/")
    original_name = models.CharField(max_length=255, blank=True, default="")
    uploaded_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    note = models.CharField(max_length=255, blank=True, default="")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at"]

    def __str__(self):
        return self.original_name or self.file.name


class ArborAbsenceSnapshot(models.Model):
    arbor_id = models.CharField(max_length=50, unique=True)
    staff_arbor_id = models.CharField(max_length=50, blank=True, default="")
    staff_name = models.CharField(max_length=255, blank=True, default="")
    start_datetime = models.DateTimeField(null=True, blank=True)
    end_datetime = models.DateTimeField(null=True, blank=True)
    category = models.CharField(max_length=255, blank=True, default="")
    sickness_category = models.CharField(max_length=255, blank=True, default="")
    raw_data = models.JSONField(default=dict, blank=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Arbor absence {self.arbor_id} — {self.staff_name}"


class ReturnToWorkRecord(models.Model):
    STATUS_CHOICES = [
        ("pending_staff", "Waiting for staff"),
        ("pending_review", "Awaiting PA/HR review"),
        ("closed", "Closed"),
        ("escalated", "Referred to Business Manager"),
        ("meeting_arranged", "Meeting arranged"),
    ]

    absence_snapshot = models.ForeignKey(
        ArborAbsenceSnapshot,
        on_delete=models.CASCADE,
        related_name="rtw_records",
    )
    staff_user = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rtw_records",
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending_staff",
    )
    form_submission = models.OneToOneField(
        FormSubmission,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    reviewer_notes = models.TextField(blank=True)
    escalation_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rtw_reviews",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"RTW — {self.absence_snapshot.staff_name}"
