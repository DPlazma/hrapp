from django.conf import settings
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
        ("policy_quiz", "Policy acknowledgement quiz"),
        ("custom", "Custom form"),
    ]
    PURPOSE_POLICY = "policy"
    PURPOSE_WORKFLOW = "workflow"
    PURPOSE_BOTH = "both"
    PURPOSE_CHOICES = [
        (PURPOSE_POLICY, "Policy"),
        (PURPOSE_WORKFLOW, "Workflow"),
        (PURPOSE_BOTH, "Both"),
    ]

    # Stable lineage id so each form can have its own version history.
    # System forms use the workflow_type ("rtw", …); user forms use a slug key.
    key = models.SlugField(max_length=80, default="")
    name = models.CharField(max_length=120, blank=True, default="")
    purpose = models.CharField(
        max_length=20,
        choices=PURPOSE_CHOICES,
        default=PURPOSE_POLICY,
        help_text="Where this form can be used: policies, workflows, or both.",
    )
    workflow_type = models.CharField(max_length=50, choices=WORKFLOW_TYPES)
    version = models.PositiveIntegerField(default=1)
    schema = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    is_staff_form = models.BooleanField(
        default=False,
        help_text="Show on the Staff forms page with a shareable fill link for logged-in staff.",
    )
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "workflow_type", "-version"]
        unique_together = ["key", "version"]

    def __str__(self):
        label = self.display_name
        return f"{label} v{self.version}"

    @property
    def display_name(self):
        return (self.name or "").strip() or self.get_workflow_type_display()

    @property
    def is_policy_form(self):
        return self.purpose in {self.PURPOSE_POLICY, self.PURPOSE_BOTH}

    @property
    def is_workflow_form(self):
        return self.purpose in {self.PURPOSE_WORKFLOW, self.PURPOSE_BOTH}

    @property
    def appears_on_staff_forms(self):
        """Policy-only forms never appear on the Staff forms page."""
        return bool(self.is_staff_form) and self.purpose != self.PURPOSE_POLICY

    @classmethod
    def active_staff_forms(cls):
        return (
            cls.objects.filter(is_active=True, is_staff_form=True)
            .exclude(purpose=cls.PURPOSE_POLICY)
            .order_by("name", "key")
        )

    @property
    def is_quiz(self):
        """Policy-facing forms get correct-answer scoring in the builder."""
        return self.is_policy_form

    @property
    def purpose_label(self):
        return dict(self.PURPOSE_CHOICES).get(self.purpose, self.purpose)

    # Back-compat aliases used by older templates
    @property
    def category(self):
        return self.purpose

    @property
    def category_label(self):
        return self.purpose_label

    @classmethod
    def get_active(cls, workflow_type):
        """Active form for a system workflow key (rtw / planned_absence)."""
        return (
            cls.objects.filter(key=workflow_type, is_active=True)
            .order_by("-version")
            .first()
            or cls.objects.filter(workflow_type=workflow_type, is_active=True)
            .order_by("-version")
            .first()
        )

    @classmethod
    def get_active_by_key(cls, key):
        return (
            cls.objects.filter(key=key, is_active=True)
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
    arbor_category_id = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Arbor StaffAbsenceCategory id chosen by BM/Head.",
    )
    arbor_category_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Display name cached when the category was chosen.",
    )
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
        if self.status not in self.CANCELABLE_STATUSES:
            return False
        if self.requester_id == user.id:
            return True
        # Named workflow reviewers may cancel; Absence permission is view-only.
        from core.models import WorkflowRoleConfig
        from workflows.workflow_schema import find_step, user_is_named_on_step

        def _named(step_id, *role_keys):
            wf = WorkflowDefinition.get_active("planned_absence")
            step = find_step(wf, step_id) if wf else None
            if step and user_is_named_on_step(user, step):
                return True
            for key in role_keys:
                role = WorkflowRoleConfig.objects.filter(role_key=key).first()
                if role and user in (role.assigned_user, role.backup_user):
                    return True
            return False

        return _named(
            "bm_review", "business_manager", "deputy_head"
        ) or _named("head_approval", "head_teacher")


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
    working_days = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    working_hours = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    raw_data = models.JSONField(default=dict, blank=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Arbor absence {self.arbor_id} — {self.staff_name}"

    @staticmethod
    def _decimal_from_raw(raw, *keys):
        from decimal import Decimal, InvalidOperation

        raw = raw or {}
        for key in keys:
            value = raw.get(key)
            if value is None or value == "":
                continue
            try:
                return Decimal(str(value))
            except (InvalidOperation, TypeError, ValueError):
                continue
        return None

    @property
    def working_days_value(self):
        """Arbor working days lost (stored column, else raw payload)."""
        if self.working_days is not None:
            return self.working_days
        return self._decimal_from_raw(
            self.raw_data,
            "workingDays",
            "actualWorkingDays",
            "calculatedWorkingDays",
        )

    @property
    def working_hours_value(self):
        if self.working_hours is not None:
            return self.working_hours
        return self._decimal_from_raw(
            self.raw_data,
            "workingHours",
            "actualWorkingHours",
            "calculatedWorkingHours",
        )

    @property
    def narrative(self):
        """Free-text notes from Arbor's absence Details / narrative column."""
        return ((self.raw_data or {}).get("narrative") or "").strip()

    @property
    def detail_label(self):
        """Identifying detail beyond category: Arbor Details (narrative), else sickness type."""
        note = self.narrative
        if note:
            return note
        return (self.sickness_category or "").strip()

    @property
    def category_display(self):
        """Category with Arbor details, e.g. 'Sickness — Migraine.'."""
        cat = (self.category or "").strip() or "Sickness"
        detail = self.detail_label
        if detail and detail.lower() != cat.lower():
            return f"{cat} — {detail}"
        return cat


class ReturnToWorkRecord(models.Model):
    STATUS_CHOICES = [
        ("pending_staff", "Waiting for staff"),
        ("pending_review", "Awaiting PA/HR review"),
        ("closed", "Closed"),
        ("escalated", "Referred to Business Manager"),
        ("further_action", "Further action required"),
        ("meeting_arranged", "Meeting arranged"),
        ("dismissed", "Dismissed"),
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
    escalated_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Set when referred to BM; kept after the record is closed.",
    )
    reviewed_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rtw_reviews",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    dismiss_reason = models.TextField(blank=True, default="")
    dismissed_at = models.DateTimeField(null=True, blank=True)
    dismissed_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rtw_dismissals",
    )
    last_reminded_at = models.DateTimeField(null=True, blank=True)
    reminder_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["staff_user", "status"]),
            models.Index(fields=["status", "created_at"]),
        ]

    def __str__(self):
        return f"RTW — {self.absence_snapshot.staff_name}"

    def absence_has_ended(self, when=None):
        """True when Arbor has an end datetime that is not in the future."""
        when = when or timezone.now()
        snap = getattr(self, "absence_snapshot", None)
        if not snap or not snap.end_datetime:
            return False
        return snap.end_datetime <= when

    @classmethod
    def pending_staff_due(cls, when=None):
        """
        Staff forms that should be actioned now.

        RTWs can exist while an absence is later extended in Arbor; those stay
        on file but must not appear until the end datetime is again in the past.
        """
        when = when or timezone.now()
        return cls.objects.filter(
            status="pending_staff",
            absence_snapshot__end_datetime__isnull=False,
            absence_snapshot__end_datetime__lte=when,
        )

    @property
    def was_escalated(self):
        return bool(self.escalated_at) or self.status == "escalated" or bool(
            (self.escalation_reason or "").strip()
        )


class WorkflowCase(models.Model):
    """A running instance of a timed / multi-step workflow (e.g. probation)."""

    STATUS_OPEN = "open"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_OPEN, "Open"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    workflow_key = models.SlugField(max_length=50)
    workflow_definition = models.ForeignKey(
        WorkflowDefinition,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cases",
    )
    subject_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workflow_cases",
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN
    )
    start_date = models.DateField(
        help_text="Anchor date for timed waits (usually contract / probation start).",
    )
    track = models.CharField(max_length=20, blank=True, default="")
    outcome = models.CharField(max_length=40, blank=True, default="")
    outcome_notes = models.TextField(blank=True, default="")
    current_step_id = models.CharField(max_length=80, blank=True, default="")
    meta = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_cases_started",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["workflow_key", "status"]),
            models.Index(fields=["subject_user", "status"]),
        ]

    def __str__(self):
        return f"{self.workflow_key} — {self.subject_user} ({self.status})"


class WorkflowStepInstance(models.Model):
    STATUS_PENDING = "pending"
    STATUS_WAITING = "waiting"
    STATUS_ACTIVE = "active"
    STATUS_COMPLETED = "completed"
    STATUS_SKIPPED = "skipped"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_WAITING, "Waiting"),
        (STATUS_ACTIVE, "Active"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_SKIPPED, "Skipped"),
    ]

    case = models.ForeignKey(
        WorkflowCase, on_delete=models.CASCADE, related_name="steps"
    )
    step_id = models.CharField(max_length=80)
    step_type = models.CharField(max_length=30)
    label = models.CharField(max_length=200)
    sort_order = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_step_assignments",
    )
    due_at = models.DateTimeField(null=True, blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_steps_completed",
    )
    form_submission = models.ForeignKey(
        FormSubmission,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_steps",
    )
    form_key = models.CharField(max_length=50, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    last_reminded_at = models.DateTimeField(null=True, blank=True)
    config = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["sort_order", "id"]
        unique_together = [("case", "step_id")]
        indexes = [
            models.Index(fields=["status", "due_at"]),
            models.Index(fields=["assignee", "status"]),
        ]

    def __str__(self):
        return f"{self.case_id}:{self.step_id} ({self.status})"


class WorkflowStartSuggestion(models.Model):
    """HR inbox item: possible workflow start (e.g. new Arbor contract)."""

    STATUS_PENDING = "pending"
    STATUS_STARTED = "started"
    STATUS_DISMISSED = "dismissed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_STARTED, "Started"),
        (STATUS_DISMISSED, "Dismissed"),
    ]

    workflow_key = models.SlugField(max_length=50, default="probation")
    subject_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workflow_start_suggestions",
    )
    suggested_start_date = models.DateField(null=True, blank=True)
    source = models.CharField(max_length=40, default="arbor_contract")
    source_ref = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    detail = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="workflow_suggestions_resolved",
    )
    resulting_case = models.ForeignKey(
        WorkflowCase,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="start_suggestions",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "workflow_key"]),
        ]

    def __str__(self):
        return f"Suggest {self.workflow_key} for {self.subject_user}"
