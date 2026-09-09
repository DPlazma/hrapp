from django.conf import settings
from django.db import models


class StaffProfile(models.Model):
    ROLE_CHOICES = [
        ("staff", "Staff"),
        ("admin", "HR Admin"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staffprofile",
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="staff")
    arbor_staff_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        help_text="Arbor Staff ID (matches Entra employeeId Stf_<id>).",
    )

    class Meta:
        ordering = ["user__last_name", "user__first_name"]

    def __str__(self):
        return self.user.get_full_name() or self.user.username

    @property
    def is_hr_admin(self):
        return self.role == "admin" or self.user.is_staff
