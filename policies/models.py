import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from policies.html_utils import sanitize_policy_html


def _new_block_id():
    return uuid.uuid4().hex[:12]


SECTION_TYPES = {
    "heading_text": {
        "label": "Section",
        "description": "Main heading plus rich text.",
    },
    "subheading_text": {
        "label": "Sub-heading",
        "description": "Sub-heading under a section, plus rich text.",
    },
    "table": {
        "label": "Table",
        "description": "A table with rows and columns.",
    },
    "image": {
        "label": "Image gallery",
        "description": "One or more images, each with optional text.",
    },
}

DEFAULT_RESPONSIBILITY_TEXT = (
    "The Headteacher/Governors is responsible for ensuring that all school "
    "specification information is completed, and that the policy reflects the "
    "context and needs of the school.\n"
    "A record of the approval and review process in relation to all policies is "
    "retained in the minutes of the governing body meetings."
)

FRONT_PAGE_DETAIL_FIELDS = [
    ("approver", "Approver"),
    ("approved_date", "Date"),
    ("ratified_by", "Ratified by"),
    ("ratified_date", "Date"),
    ("reviewer", "Reviewer"),
    ("version", "Version"),
    ("review_date", "Review Date"),
    ("review_frequency", "Review Frequency"),
    ("status", "Status"),
    ("next_review_date", "Next Review Date"),
    ("on_website", "Website"),
]

REVIEW_FREQUENCY_CHOICES = [
    ("annual", "Annually"),
    ("biannual", "Every 2 years"),
    ("triennial", "Every 3 years"),
    ("termly", "Termly"),
    ("live", "Live document (no fixed review)"),
]

DOCUMENT_STATUS_CHOICES = [
    ("Statutory", "Statutory"),
    ("Recommended", "Recommended"),
    ("School", "School"),
    ("Other", "Other"),
]

WEBSITE_CHOICES = [
    ("Yes", "Yes"),
    ("No", "No"),
]

FREQUENCY_MONTHS = {
    "annual": 12,
    "biannual": 24,
    "triennial": 36,
    "termly": 4,
    "live": None,
}


def review_frequency_label(value):
    for key, label in REVIEW_FREQUENCY_CHOICES:
        if key == value:
            return label
    return value or "—"


def bump_version(version):
    """Increment minor version: 1.0 → 1.1, 1.9 → 1.10."""
    raw = (version or "1.0").strip() or "1.0"
    parts = raw.split(".")
    try:
        major = int(parts[0])
        minor = int(parts[1]) if len(parts) > 1 else 0
    except (TypeError, ValueError):
        return "1.1"
    return f"{major}.{minor + 1}"


def compute_next_review_date(review_date, frequency):
    """Return a date or None for live documents / missing inputs."""
    import calendar

    if not review_date:
        return None
    months = FREQUENCY_MONTHS.get(frequency)
    if not months:
        return None
    month_index = review_date.month - 1 + months
    year = review_date.year + month_index // 12
    month = month_index % 12 + 1
    day = min(review_date.day, calendar.monthrange(year, month)[1])
    return review_date.__class__(year, month, day)


def empty_body_blocks():
    return []


def normalize_body_block(item):
    """Clean a policy body block. Returns None if invalid."""
    if not isinstance(item, dict):
        return None
    stype = (item.get("type") or "heading_text").strip()
    if stype not in SECTION_TYPES:
        stype = "heading_text"
    title = (item.get("title") or "").strip()
    if stype in {"heading_text", "subheading_text"} and not title:
        return None
    if stype == "table" and not title:
        title = "Table"
    if stype == "image" and not title:
        title = "Image"
    sid = (item.get("id") or "").strip() or _new_block_id()

    block = {
        "id": sid,
        "type": stype,
        "title": title,
    }
    if stype in {"heading_text", "subheading_text"}:
        block["content"] = sanitize_policy_html(item.get("content") or "")
    elif stype == "table":
        headers = item.get("headers")
        if not isinstance(headers, list) or not headers:
            headers = ["Column A", "Column B"]
        rows = item.get("rows")
        if not isinstance(rows, list):
            rows = [["", ""]]
        block["headers"] = [str(h) for h in headers]
        block["rows"] = [
            [str(c) for c in (row if isinstance(row, list) else [row])]
            for row in rows
        ]
    elif stype == "image":
        images = item.get("images")
        if not isinstance(images, list):
            images = []
        cleaned_images = []
        for entry in images:
            if not isinstance(entry, dict):
                continue
            path = (entry.get("image") or "").strip()
            caption = (entry.get("caption") or "").strip()
            iid = (entry.get("id") or "").strip() or _new_block_id()
            cleaned_images.append(
                {"id": iid, "image": path, "caption": caption}
            )
        # Back-compat: single image/caption fields → gallery list
        legacy_image = (item.get("image") or "").strip()
        legacy_caption = (item.get("caption") or "").strip()
        if legacy_image and not any(i["image"] == legacy_image for i in cleaned_images):
            cleaned_images.insert(
                0,
                {
                    "id": _new_block_id(),
                    "image": legacy_image,
                    "caption": legacy_caption,
                },
            )
        elif legacy_caption and cleaned_images and not cleaned_images[0]["caption"]:
            cleaned_images[0]["caption"] = legacy_caption
        block["images"] = cleaned_images
    return block


# Backwards-compatible aliases used by older preview helpers
def normalize_section(item):
    return normalize_body_block(item)


def default_template_sections():
    return []


class PolicyTemplate(models.Model):
    """Branding / front-page shell for policies (no body content)."""

    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    organisation_name = models.CharField(
        max_length=200,
        blank=True,
        default="West Gate School",
    )
    header_text = models.CharField(
        max_length=255,
        blank=True,
        default="LEARNING FOR LIFE",
        help_text="Tagline under the logo (e.g. LEARNING FOR LIFE).",
    )
    footer_text = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Optional footer line on published policies.",
    )
    logo = models.ImageField(
        upload_to="policy_templates/logos/",
        blank=True,
        null=True,
    )
    responsibility_text = models.TextField(
        blank=True,
        default=DEFAULT_RESPONSIBILITY_TEXT,
        help_text=(
            "Shown on the front page under the document details table "
            "(Headteacher / Governing Body responsibilities)."
        ),
    )
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policy_templates_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def clone(self, *, created_by=None, name=None):
        new = PolicyTemplate(
            name=name or f"Copy of {self.name}",
            description=self.description,
            organisation_name=self.organisation_name,
            header_text=self.header_text,
            footer_text=self.footer_text,
            logo=self.logo,
            responsibility_text=self.responsibility_text,
            is_active=True,
            created_by=created_by,
        )
        new.save()
        return new


class Policy(models.Model):
    """A school policy document written against a template."""

    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_RETIRED = "retired"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_PUBLISHED, "Published"),
        (STATUS_RETIRED, "Retired"),
    ]

    template = models.ForeignKey(
        PolicyTemplate,
        on_delete=models.PROTECT,
        related_name="policies",
    )
    title = models.CharField(max_length=255)
    subtitle = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_DRAFT,
    )
    version = models.CharField(max_length=20, blank=True, default="1.0")

    # Front-page document details (filled when writing / publishing)
    approver = models.CharField(max_length=120, blank=True, default="Headteacher")
    approved_date = models.DateField(null=True, blank=True)
    ratified_by = models.CharField(
        max_length=120,
        blank=True,
        default="Approved by Governors",
    )
    ratified_date = models.DateField(null=True, blank=True)
    reviewer = models.CharField(max_length=120, blank=True, default="")
    review_date = models.DateField(null=True, blank=True)
    review_frequency = models.CharField(
        max_length=20,
        choices=REVIEW_FREQUENCY_CHOICES,
        default="annual",
    )
    document_status = models.CharField(
        max_length=60,
        choices=DOCUMENT_STATUS_CHOICES,
        blank=True,
        default="Statutory",
        help_text="Shown on the front-page details table (e.g. Statutory).",
    )
    next_review_date = models.DateField(
        null=True,
        blank=True,
        help_text="Usually calculated from review date + frequency.",
    )
    on_website = models.CharField(
        max_length=20,
        choices=WEBSITE_CHOICES,
        blank=True,
        default="Yes",
    )

    body_blocks = models.JSONField(default=empty_body_blocks)
    # [{version, date, summary}, ...] — shown at end of document
    history_entries = models.JSONField(default=list, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policies_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policies_updated",
    )
    owners = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="owned_policies",
        help_text="Authors responsible for maintaining and reviewing this policy.",
    )
    quiz_form = models.ForeignKey(
        "workflows.FormDefinition",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policy_quizzes",
        help_text="Optional quiz staff must pass when acknowledging.",
        limit_choices_to={
            "is_active": True,
            "purpose__in": ["policy", "both"],
        },
    )
    quiz_pass_percent = models.PositiveSmallIntegerField(
        default=100,
        help_text="Minimum score (0–100) required to acknowledge when a quiz is set.",
    )
    review_last_reminded_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Last time owners were emailed about an approaching review.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["title"]
        verbose_name_plural = "policies"

    def __str__(self):
        return self.title

    def mark_published(self, *, bump=True):
        """Publish; bump version when re-publishing an already-published policy."""
        if bump and self.status == self.STATUS_PUBLISHED:
            self.version = bump_version(self.version)
        elif not (self.version or "").strip():
            self.version = "1.0"
        self.status = self.STATUS_PUBLISHED
        if not self.published_at:
            self.published_at = timezone.now()
        if not self.approved_date:
            self.approved_date = timezone.localdate()
        if not self.review_date:
            self.review_date = self.approved_date
        if self.review_frequency == "live":
            self.next_review_date = None
        else:
            calculated = compute_next_review_date(
                self.review_date, self.review_frequency
            )
            if calculated:
                self.next_review_date = calculated

    def refresh_assignment_versions(self):
        """After publish/re-publish, require re-acknowledgement of this version."""
        self.assignments.update(required_version=self.version or "1.0")

    def append_history_entry(self, *, summary="", date=None):
        """Add or update a document-history row for the current version."""
        entries = list(self.history_entries or [])
        version = (self.version or "1.0").strip() or "1.0"
        if date is None:
            date = timezone.localdate().isoformat()
        summary = (summary or "").strip() or "Published"
        if entries and str(entries[-1].get("version") or "") == version:
            entries[-1] = {
                "version": version,
                "date": date,
                "summary": summary or entries[-1].get("summary") or "Published",
            }
        else:
            entries.append({"version": version, "date": date, "summary": summary})
        self.history_entries = entries


class PolicyAssignment(models.Model):
    """A staff member who must read and acknowledge a policy."""

    policy = models.ForeignKey(
        Policy,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="policy_assignments",
    )
    required_version = models.CharField(max_length=20, default="1.0")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policy_assignments_made",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    ack_last_reminded_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Last time this assignee was emailed about an outstanding acknowledgement.",
    )

    class Meta:
        ordering = ["user__last_name", "user__first_name", "policy__title"]
        unique_together = [("policy", "user")]

    def __str__(self):
        return f"{self.user} → {self.policy} (v{self.required_version})"

    def is_acknowledged(self):
        return self.acknowledgements.filter(
            policy_version=self.required_version
        ).exists()


class PolicyAcknowledgement(models.Model):
    """Record that a user acknowledged a specific policy version."""

    policy = models.ForeignKey(
        Policy,
        on_delete=models.CASCADE,
        related_name="acknowledgements",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="policy_acknowledgements",
    )
    assignment = models.ForeignKey(
        PolicyAssignment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acknowledgements",
    )
    policy_version = models.CharField(max_length=20)
    acknowledged_at = models.DateTimeField(auto_now_add=True)
    form_submission = models.ForeignKey(
        "workflows.FormSubmission",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="policy_acknowledgements",
    )
    score_percent = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-acknowledged_at"]
        unique_together = [("policy", "user", "policy_version")]

    def __str__(self):
        return f"{self.user} acked {self.policy} v{self.policy_version}"
