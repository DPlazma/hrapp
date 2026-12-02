from django.contrib import admin

from core.models import ArborSettings, ArborSyncLog, EmailSettings, NotificationSettings, PortalSettings, SSOSettings, WorkflowRoleConfig
from staff.models import StaffProfile
from workflows.models import (
    AbsenceAttachment,
    ArborAbsenceSnapshot,
    FormDefinition,
    FormSubmission,
    PlannedAbsenceRequest,
    ReturnToWorkRecord,
    WorkflowDefinition,
)

admin.site.register(ArborSettings)
admin.site.register(EmailSettings)
admin.site.register(NotificationSettings)
admin.site.register(PortalSettings)
admin.site.register(SSOSettings)
admin.site.register(WorkflowRoleConfig)
admin.site.register(ArborSyncLog)
admin.site.register(StaffProfile)
admin.site.register(FormDefinition)
admin.site.register(FormSubmission)
admin.site.register(PlannedAbsenceRequest)
admin.site.register(AbsenceAttachment)
admin.site.register(ArborAbsenceSnapshot)
admin.site.register(ReturnToWorkRecord)
admin.site.register(WorkflowDefinition)
