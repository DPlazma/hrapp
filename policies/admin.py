from django.contrib import admin

from policies.models import (
    Policy,
    PolicyAcknowledgement,
    PolicyAssignment,
    PolicyTemplate,
)


@admin.register(PolicyTemplate)
class PolicyTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "organisation_name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name", "organisation_name")


@admin.register(Policy)
class PolicyAdmin(admin.ModelAdmin):
    list_display = ("title", "template", "version", "status", "updated_at")
    list_filter = ("status", "template")
    search_fields = ("title",)


@admin.register(PolicyAssignment)
class PolicyAssignmentAdmin(admin.ModelAdmin):
    list_display = ("policy", "user", "required_version", "assigned_at", "assigned_by")
    list_filter = ("policy",)
    search_fields = ("policy__title", "user__username", "user__first_name", "user__last_name")
    raw_id_fields = ("user", "assigned_by", "policy")


@admin.register(PolicyAcknowledgement)
class PolicyAcknowledgementAdmin(admin.ModelAdmin):
    list_display = ("policy", "user", "policy_version", "acknowledged_at")
    list_filter = ("policy",)
    search_fields = ("policy__title", "user__username", "user__first_name", "user__last_name")
    raw_id_fields = ("user", "policy", "assignment")
