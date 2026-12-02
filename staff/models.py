from django.conf import settings
from django.db import models


class StaffProfile(models.Model):
    ROLE_CHOICES = [
        ("staff", "Staff"),
        ("admin", "HR Admin"),
    ]
    TRACK_CHOICES = [
        ("6_6", "6 + 6 months (standard)"),
        ("3_3", "3 + 3 months (final at 12)"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staffprofile",
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="staff")
    is_policy_author = models.BooleanField(
        default=False,
        help_text="Can manage policy templates and the policy library.",
    )
    can_manage_rtw = models.BooleanField(
        default=False,
        help_text="Can use the return-to-work chase list, reminders, and dismissals.",
    )
    can_manage_absence = models.BooleanField(
        default=False,
        help_text="Can view other people's planned absence requests on Home (read-only unless named in the workflow).",
    )
    can_manage_probation = models.BooleanField(
        default=False,
        help_text="Can run probation: HR inbox, start cases, and edit probation details.",
    )
    can_view_staff_records = models.BooleanField(
        default=False,
        help_text="Can open staff records and reports.",
    )
    arbor_staff_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        help_text="Arbor Staff ID (matches Entra employeeId Stf_<id>).",
    )
    line_manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="line_reports",
        help_text="Line manager for probation and other workflows.",
    )
    pathway_lead = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pathway_reports",
        help_text="Pathway lead for probation and other workflows.",
    )
    probation_start_date = models.DateField(
        null=True,
        blank=True,
        help_text="Contract / probation start date used for timed reviews.",
    )
    probation_track = models.CharField(
        max_length=20,
        choices=TRACK_CHOICES,
        blank=True,
        default="6_6",
        help_text="Default probation timing track.",
    )

    class Meta:
        ordering = ["user__last_name", "user__first_name"]

    def __str__(self):
        return self.user.get_full_name() or self.user.username

    @property
    def is_hr_admin(self):
        return self.role == "admin" or self.user.is_staff
