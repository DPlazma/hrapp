import json
from datetime import date, timedelta

from allauth.account.views import LoginView
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST


class LocalLoginView(LoginView):
    """Username/password sign-in, kept off the main Microsoft login page."""

    template_name = "account/local_login.html"

from core.arbor import get_arbor_client, staff_email_from_arbor
from core.decorators import admin_required
from core.models import (
    ArborSettings,
    ArborSyncLog,
    EmailSettings,
    NotificationSettings,
    PortalSettings,
    SSOSettings,
    WorkflowRoleConfig,
)
from core.sso import bootstrap_sso_from_env, get_callback_urls, sync_social_apps
from core.user_access import build_user_access_rows
from policies.access import can_use_policies
from staff.models import StaffProfile
from workflows.form_schema import (
    FIELD_TYPES,
    allowed_filled_by_ids,
    filled_by_choices_for_form,
    serialize_filled_by,
    validate_form_schema,
)
from workflows.models import FormDefinition, WorkflowDefinition
from workflows.workflow_schema import (
    ACTION_CHOICES,
    ASSIGNEE_MODES,
    CAPTURE_CHOICES,
    EMAIL_IMPORTANCE,
    EMAIL_PLACEHOLDER_HELP,
    EMAIL_TO_MODES,
    SHOW_PRIOR_MODES,
    STEP_TYPES,
    TRIGGERS,
    WAIT_FROM_MODES,
    WAIT_UNITS,
    validate_workflow_definition,
    with_decision_email_defaults,
)


def _rtw_list_period_bounds(period, today=None):
    """Inclusive dates for the awaiting-RTW timescale filter. None means all time."""
    today = today or timezone.localdate()
    if period == "this_week":
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if period == "last_week":
        this_monday = today - timedelta(days=today.weekday())
        start = this_monday - timedelta(days=7)
        return start, this_monday - timedelta(days=1)
    if period == "this_month":
        return today.replace(day=1), today
    if period == "last_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    return None


@login_required
def dashboard(request):
    from workflows.models import PlannedAbsenceRequest, ReturnToWorkRecord
    from workflows.views import (
        _involved_in_step,
        _bm_review_ui,
        _head_review_ui,
        _rtw_absence_summary,
        _rtw_bm_ui,
        _rtw_review_ui,
        _rtw_staff_name,
        _rtw_waiting_days,
    )

    my_requests = PlannedAbsenceRequest.objects.filter(requester=request.user)[:25]
    awaiting_evidence = PlannedAbsenceRequest.objects.filter(
        requester=request.user,
        status="awaiting_evidence",
    )[:10]
    pending_rtw_qs = ReturnToWorkRecord.pending_staff_due().filter(
        staff_user=request.user,
    )
    pending_rtw = list(pending_rtw_qs.select_related("absence_snapshot")[:10])

    pending_policies = []
    if can_use_policies(request.user):
        from policies.assignments import assignments_for_user

        outstanding_policies, _ = assignments_for_user(request.user)
        pending_policies = outstanding_policies[:10]

    pending_tasks = []
    awaiting_staff_rtw = []
    awaiting_staff_rtw_count = 0
    awaiting_staff_rtw_total = 0
    rtw_period = "all"
    rtw_period_choices = [
        ("all", "All time"),
        ("this_week", "This week"),
        ("last_week", "Last week"),
        ("this_month", "This month"),
        ("last_month", "Last month"),
    ]

    if _involved_in_step(
        request.user,
        "planned_absence",
        "bm_review",
        "business_manager",
        "deputy_head",
        active_only=True,
    ):
        step_label = _bm_review_ui()["step_label"]
        for req in PlannedAbsenceRequest.objects.filter(
            status__in=["submitted", "with_bm"]
        ).select_related("requester")[:10]:
            pending_tasks.append(
                {
                    "step_label": step_label,
                    "who": req.requester.get_full_name() or req.requester.username,
                    "summary": f"{req.period_display()} — {req.absence_type}",
                    "url_name": "workflows:bm_review",
                    "pk": req.pk,
                }
            )

    if _involved_in_step(
        request.user,
        "planned_absence",
        "head_approval",
        "head_teacher",
        active_only=True,
    ):
        step_label = _head_review_ui()["step_label"]
        for req in PlannedAbsenceRequest.objects.filter(
            status="with_head"
        ).select_related("requester")[:10]:
            pending_tasks.append(
                {
                    "step_label": step_label,
                    "who": req.requester.get_full_name() or req.requester.username,
                    "summary": f"{req.period_display()} — {req.absence_type}",
                    "url_name": "workflows:head_review",
                    "pk": req.pk,
                }
            )

    from workflows.views import _rtw_covers_record

    if _involved_in_step(request.user, "rtw", "rtw_review", "rtw_reviewer"):
        step_label = _rtw_review_ui()["step_label"]
        added = 0
        for record in ReturnToWorkRecord.objects.filter(
            status="pending_review"
        ).select_related("absence_snapshot", "staff_user"):
            if not _rtw_covers_record(request.user, record):
                continue
            pending_tasks.append(
                {
                    "step_label": step_label,
                    "who": _rtw_staff_name(record),
                    "summary": _rtw_absence_summary(record),
                    "url_name": "workflows:rtw_review",
                    "pk": record.pk,
                }
            )
            added += 1
            if added >= 10:
                break

    from staff.access import can_manage_absence, can_manage_rtw

    if can_manage_rtw(request.user):
        # Homepage chase list: absences that started on/after this date only.
        rtw_period = (request.GET.get("rtw_period") or "all").strip()
        if rtw_period not in {key for key, _label in rtw_period_choices}:
            rtw_period = "all"
        from workflows.rtw_policy import RTW_ACADEMIC_YEAR_START

        awaiting_qs = (
            ReturnToWorkRecord.pending_staff_due()
            .filter(
                absence_snapshot__start_datetime__date__gte=RTW_ACADEMIC_YEAR_START
            )
            .select_related("absence_snapshot", "staff_user")
            .order_by("-absence_snapshot__end_datetime", "-created_at")
        )
        awaiting_staff_rtw_total = awaiting_qs.count()
        period_bounds = _rtw_list_period_bounds(rtw_period)
        if period_bounds:
            start, end = period_bounds
            awaiting_qs = awaiting_qs.filter(
                absence_snapshot__end_datetime__date__gte=start,
                absence_snapshot__end_datetime__date__lte=end,
            )
        awaiting_staff_rtw_count = awaiting_qs.count()
        from workflows.notifications import user_email as resolve_user_email

        for record in awaiting_qs:
            awaiting_staff_rtw.append(
                {
                    "pk": record.pk,
                    "who": _rtw_staff_name(record),
                    "summary": _rtw_absence_summary(record),
                    "waiting_days": _rtw_waiting_days(record),
                    "has_email": bool(resolve_user_email(record.staff_user)),
                    "linked": bool(record.staff_user_id),
                    "staff_user_id": record.staff_user_id,
                    "last_reminded_at": record.last_reminded_at,
                    "reminder_count": record.reminder_count,
                }
            )

    absence_desk = []
    absence_desk_count = 0
    absence_desk_filter = "open"
    show_absence_desk = can_manage_absence(request.user)
    if show_absence_desk:
        absence_desk_filter = (request.GET.get("absence_show") or "open").strip()
        if absence_desk_filter not in {"open", "completed"}:
            absence_desk_filter = "open"
        open_statuses = set(PlannedAbsenceRequest.CANCELABLE_STATUSES) | {
            "approved",
            "sync_failed",
        }
        completed_statuses = {"declined", "cancelled", "synced"}
        status_set = (
            open_statuses if absence_desk_filter == "open" else completed_statuses
        )
        absence_qs = (
            PlannedAbsenceRequest.objects.filter(status__in=status_set)
            .select_related("requester")
            .order_by("-updated_at", "-created_at")
        )
        absence_desk_count = absence_qs.count()
        for req in absence_qs[:50]:
            absence_desk.append(
                {
                    "pk": req.pk,
                    "who": req.requester.get_full_name() or req.requester.username,
                    "summary": f"{req.period_display()} — {req.absence_type}",
                    "status": req.get_status_display(),
                    "status_key": req.status,
                }
            )

    if _involved_in_step(request.user, "rtw", "bm_meeting", "business_manager"):
        step_label = _rtw_bm_ui()["step_label"]
        added = 0
        for record in ReturnToWorkRecord.objects.filter(
            status="escalated"
        ).select_related("absence_snapshot", "staff_user"):
            if not _rtw_covers_record(request.user, record):
                continue
            pending_tasks.append(
                {
                    "step_label": step_label,
                    "who": _rtw_staff_name(record),
                    "summary": _rtw_absence_summary(record),
                    "url_name": "workflows:rtw_review",
                    "pk": record.pk,
                }
            )
            added += 1
            if added >= 10:
                break

    from staff.access import can_manage_probation
    from workflows.case_views import my_case_tasks
    from workflows.models import WorkflowStartSuggestion

    case_tasks = my_case_tasks(request.user)
    for step in case_tasks:
        pending_tasks.append(
            {
                "step_label": step.label,
                "who": (
                    step.case.subject_user.get_full_name()
                    or step.case.subject_user.username
                ),
                "summary": step.case.workflow_key,
                "url_name": "workflows:case_detail",
                "pk": step.case_id,
            }
        )

    show_workflow_cases = can_manage_probation(request.user)
    hr_inbox_count = 0
    if show_workflow_cases:
        hr_inbox_count = WorkflowStartSuggestion.objects.filter(
            status=WorkflowStartSuggestion.STATUS_PENDING
        ).count()

    return render(
        request,
        "core/dashboard.html",
        {
            "my_requests": my_requests,
            "pending_tasks": pending_tasks,
            "task_count": len(pending_tasks) + pending_rtw_qs.count(),
            "awaiting_evidence": awaiting_evidence,
            "pending_rtw": pending_rtw,
            "pending_policies": pending_policies,
            "awaiting_staff_rtw": awaiting_staff_rtw,
            "awaiting_staff_rtw_count": awaiting_staff_rtw_count,
            "awaiting_staff_rtw_total": awaiting_staff_rtw_total,
            "rtw_period": rtw_period,
            "rtw_period_choices": rtw_period_choices,
            "show_absence_desk": show_absence_desk,
            "absence_desk": absence_desk,
            "absence_desk_count": absence_desk_count,
            "absence_desk_filter": absence_desk_filter,
            "is_hr_admin": request.user.is_staff,
            "hr_inbox_count": hr_inbox_count,
            "show_workflow_cases": show_workflow_cases,
        },
    )


@admin_required
def settings_hub(request):
    return render(request, "core/settings_hub.html")


@admin_required
def arbor_settings(request):
    cfg = ArborSettings.load()
    if request.method == "POST":
        cfg.base_url = request.POST.get("base_url", "").strip()
        cfg.app_username = request.POST.get("app_username", "").strip()
        if request.POST.get("api_key"):
            cfg.api_key = request.POST.get("api_key", "").strip()
        cfg.enabled = request.POST.get("enabled") == "on"
        cfg.save()
        messages.success(request, "Arbor settings saved.")
        return redirect("core:arbor_settings")
    return render(request, "core/arbor_settings.html", {"arbor": cfg})


@admin_required
@require_POST
def arbor_test_connection(request):
    client, err = get_arbor_client()
    if err:
        return JsonResponse({"ok": False, "msg": err})
    ok, msg = client.test_connection()
    if ok:
        cfg = ArborSettings.load()
        cfg.last_connected = timezone.now()
        cfg.save()
    return JsonResponse({"ok": ok, "msg": msg})


@admin_required
def arbor_category_map(request):
    from workflows.arbor_writeback import portal_absence_types, suggest_category_map

    cfg = ArborSettings.load()
    client, err = get_arbor_client()
    categories = []
    fetch_error = ""
    if client:
        try:
            categories = client.fetch_staff_absence_categories()
        except Exception as exc:
            fetch_error = str(exc)
    elif err:
        fetch_error = err

    if request.method == "POST":
        action = request.POST.get("action", "save")
        if action == "suggest" and categories:
            cfg.absence_category_map = suggest_category_map(categories)
            cfg.save(update_fields=["absence_category_map", "updated_at"])
            messages.success(request, "Suggested mappings applied — review and save if needed.")
            return redirect("core:arbor_category_map")

        mapping = {}
        for portal_type in portal_absence_types():
            cid = request.POST.get(f"map_{portal_type}", "").strip()
            if cid:
                mapping[portal_type] = cid
        cfg.absence_category_map = mapping
        cfg.save(update_fields=["absence_category_map", "updated_at"])
        messages.success(request, "Absence category mappings saved.")
        return redirect("core:arbor_category_map")

    current = cfg.absence_category_map or {}
    rows = [
        {"portal_type": t, "mapped_id": str(current.get(t, ""))}
        for t in portal_absence_types()
    ]
    return render(
        request,
        "core/arbor_category_map.html",
        {
            "rows": rows,
            "categories": categories,
            "fetch_error": fetch_error,
        },
    )


@admin_required
def email_settings(request):
    cfg = EmailSettings.load()
    if request.method == "POST":
        if request.POST.get("action") == "test":
            to_addr = request.user.email
            if not to_addr:
                messages.error(request, "Your user account has no email address to test with.")
            else:
                from core.email import send_test_email

                ok, detail = send_test_email(to_addr)
                if ok:
                    messages.success(request, f"Test email sent to {to_addr}.")
                else:
                    messages.error(request, f"Test email failed: {detail}")
            return redirect("core:email_settings")

        cfg.smtp_host = request.POST.get("smtp_host", "").strip()
        cfg.smtp_port = int(request.POST.get("smtp_port", 587) or 587)
        cfg.smtp_use_tls = request.POST.get("smtp_use_tls") == "on"
        cfg.smtp_username = request.POST.get("smtp_username", "").strip()
        if request.POST.get("smtp_password"):
            cfg.smtp_password = request.POST.get("smtp_password", "").strip()
        cfg.from_address = request.POST.get("from_address", "").strip()
        cfg.enabled = request.POST.get("enabled") == "on"
        cfg.save()
        messages.success(request, "Email settings saved.")
        return redirect("core:email_settings")
    return render(request, "core/email_settings.html", {"email_cfg": cfg})


@admin_required
def notification_settings(request):
    from collections import OrderedDict

    from django.contrib.auth import get_user_model

    from core.notification_rules import (
        NOTIFICATION_TYPES,
        RECIPIENT_GROUPS,
        default_rules,
        merged_rules,
    )

    User = get_user_model()
    cfg = NotificationSettings.load()

    if request.method == "POST":
        rules = default_rules()
        for key in NOTIFICATION_TYPES:
            enabled = request.POST.get(f"enabled_{key}") == "on"
            groups = request.POST.getlist(f"groups_{key}")
            groups = [g for g in groups if g in RECIPIENT_GROUPS]
            user_ids = [
                int(uid)
                for uid in request.POST.getlist(f"users_{key}")
                if str(uid).isdigit()
            ]
            rules[key] = {
                "enabled": enabled,
                "groups": groups,
                "user_ids": user_ids,
            }
        cfg.rules = rules
        from_raw = (request.POST.get("probation_suggest_from") or "").strip()
        if from_raw:
            from datetime import date as date_cls

            try:
                cfg.probation_suggest_from = date_cls.fromisoformat(from_raw)
            except ValueError:
                messages.error(request, "Invalid probation suggest-from date.")
                return redirect("core:notification_settings")
        cfg.save()
        messages.success(request, "Notification settings saved.")
        return redirect("core:notification_settings")

    rules = merged_rules(cfg)
    # Group types by category for the template
    by_category = OrderedDict()
    for key, meta in NOTIFICATION_TYPES.items():
        by_category.setdefault(meta["category"], []).append(
            {
                "key": key,
                "meta": meta,
                "rule": rules[key],
            }
        )

    staff_users = User.objects.filter(is_active=True).order_by(
        "last_name", "first_name", "username"
    )
    return render(
        request,
        "core/notification_settings.html",
        {
            "cfg": cfg,
            "by_category": by_category,
            "recipient_groups": RECIPIENT_GROUPS,
            "staff_users": staff_users,
        },
    )


@admin_required
def portal_settings_view(request):
    cfg = PortalSettings.load()
    if request.method == "POST":
        cfg.office_phone = request.POST.get("office_phone", "").strip()
        cfg.save()
        messages.success(request, "Portal settings saved.")
        return redirect("core:portal_settings")
    return render(request, "core/portal_settings.html", {"portal": cfg})


@admin_required
def backup_settings(request):
    from core.backup import (
        BackupError,
        build_download_zip,
        create_snapshot,
        get_snapshot,
        human_size,
        list_snapshots,
        restore_snapshot,
    )

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        try:
            if action == "create":
                snap = create_snapshot(include_env=False)
                messages.success(
                    request,
                    f"Snapshot {snap.stamp} created ({human_size(snap.size_bytes)}).",
                )
            elif action == "download":
                stamp = (request.POST.get("stamp") or "").strip()
                zip_path = build_download_zip(stamp)
                from django.http import FileResponse

                response = FileResponse(
                    open(zip_path, "rb"),
                    as_attachment=True,
                    filename=f"hrapp-backup-{stamp}.zip",
                )
                return response
            elif action == "restore":
                stamp = (request.POST.get("stamp") or "").strip()
                confirm = (request.POST.get("confirm") or "").strip()
                if confirm != "RESTORE":
                    messages.error(
                        request,
                        "Type RESTORE in the confirmation box to restore a snapshot.",
                    )
                    return redirect("core:backup_settings")
                restore_database = request.POST.get("restore_database") == "on"
                restore_media = request.POST.get("restore_media") == "on"
                if not restore_database and not restore_media:
                    messages.error(request, "Choose database and/or media to restore.")
                    return redirect("core:backup_settings")
                info = get_snapshot(stamp)
                restore_snapshot(
                    stamp,
                    restore_database=restore_database,
                    restore_media=restore_media,
                )
                messages.success(
                    request,
                    f"Restored snapshot {info.stamp}. Sign out and back in if anything looks stale.",
                )
            else:
                messages.error(request, "Unknown backup action.")
        except BackupError as exc:
            messages.error(request, str(exc))
        except Exception as exc:  # noqa: BLE001 — surface unexpected tool errors
            messages.error(request, f"Backup operation failed: {exc}")
        return redirect("core:backup_settings")

    snapshots = []
    for snap in list_snapshots():
        snapshots.append(
            {
                "stamp": snap.stamp,
                "created_at": snap.created_at,
                "size": human_size(snap.size_bytes),
                "has_database": snap.has_database,
                "has_media": snap.has_media,
                "has_env": snap.has_env,
            }
        )
    return render(
        request,
        "core/backup_settings.html",
        {"snapshots": snapshots},
    )


@admin_required
def sso_settings(request):
    cfg = bootstrap_sso_from_env()
    callbacks = get_callback_urls(request)

    if request.method == "POST":
        cfg.microsoft_enabled = request.POST.get("microsoft_enabled") == "on"
        cfg.microsoft_client_id = request.POST.get("microsoft_client_id", "").strip()
        if request.POST.get("microsoft_client_secret"):
            cfg.microsoft_client_secret = request.POST.get(
                "microsoft_client_secret", ""
            ).strip()
        cfg.microsoft_tenant_id = request.POST.get("microsoft_tenant_id", "").strip() or "common"
        cfg.google_enabled = request.POST.get("google_enabled") == "on"
        cfg.google_client_id = request.POST.get("google_client_id", "").strip()
        if request.POST.get("google_client_secret"):
            cfg.google_client_secret = request.POST.get("google_client_secret", "").strip()
        cfg.save()
        sync_social_apps(cfg)
        messages.success(request, "SSO settings saved.")
        return redirect("core:sso_settings")

    return render(
        request,
        "core/sso_settings.html",
        {"sso": cfg, "callbacks": callbacks},
    )


SYSTEM_WORKFLOW_KEYS = frozenset({"planned_absence", "rtw", "probation"})


@admin_required
def workflow_editor_list(request):
    workflows = list(
        WorkflowDefinition.objects.filter(is_active=True).order_by("name")
    )
    for wf in workflows:
        meta = TRIGGERS.get(wf.trigger, {})
        wf.trigger_label = meta.get("label", wf.trigger)
        wf.is_system = wf.key in SYSTEM_WORKFLOW_KEYS
    return render(
        request,
        "core/workflow_editor_list.html",
        {
            "workflows": workflows,
            "triggers": TRIGGERS,
        },
    )


def _unique_workflow_key(base):
    from django.utils.text import slugify

    slug = slugify(base) or "workflow"
    candidate = slug[:50]
    n = 2
    while WorkflowDefinition.objects.filter(key=candidate).exists():
        suffix = f"_{n}"
        candidate = f"{slug[: 50 - len(suffix)]}{suffix}"
        n += 1
    return candidate


def _default_new_workflow_steps():
    return [
        {
            "id": "first_step",
            "type": "form",
            "label": "First step",
            "assignee_mode": "requester",
            "assignee_user_id": None,
            "backup_user_id": None,
            "form_key": "",
            "actions": [],
            "capture": [],
            "notes": "Replace or extend this starter step.",
        }
    ]


@admin_required
@require_POST
def workflow_editor_create(request):
    name = (request.POST.get("name") or "").strip()
    if not name:
        messages.error(request, "Enter a name for the new workflow.")
        return redirect("core:workflow_editor_list")

    trigger = (request.POST.get("trigger") or "manual").strip()
    if trigger not in TRIGGERS:
        messages.error(request, "Choose a valid trigger.")
        return redirect("core:workflow_editor_list")

    description = (request.POST.get("description") or "").strip()
    key = _unique_workflow_key(name)
    WorkflowDefinition.objects.create(
        key=key,
        name=name[:120],
        description=description,
        trigger=trigger,
        form_key="",
        version=1,
        steps=_default_new_workflow_steps(),
        is_active=True,
        created_by=request.user,
    )
    messages.success(request, f"Created “{name}”. Add and configure the steps.")
    return redirect("core:workflow_editor_edit", key=key)


@admin_required
@require_POST
def workflow_editor_delete(request, key):
    if key in SYSTEM_WORKFLOW_KEYS:
        messages.error(
            request,
            "That workflow is built into the portal and can’t be deleted. "
            "You can still edit its steps.",
        )
        return redirect("core:workflow_editor_list")

    active = WorkflowDefinition.get_active(key)
    if not active:
        messages.error(request, "Workflow not found.")
        return redirect("core:workflow_editor_list")

    from workflows.models import WorkflowCase

    open_cases = WorkflowCase.objects.filter(
        workflow_key=key, status=WorkflowCase.STATUS_OPEN
    ).count()
    if open_cases:
        messages.error(
            request,
            f"Cannot delete “{active.name}” — {open_cases} open case(s) still use it. "
            "Cancel or finish those first.",
        )
        return redirect("core:workflow_editor_list")

    name = active.name
    WorkflowDefinition.objects.filter(key=key, is_active=True).update(is_active=False)
    messages.success(request, f"Deleted “{name}”.")
    return redirect("core:workflow_editor_list")


@admin_required
def workflow_editor_edit(request, key):
    workflow = WorkflowDefinition.get_active(key)
    if not workflow:
        messages.error(request, "Workflow not found.")
        return redirect("core:workflow_editor_list")

    staff_users = StaffProfile.objects.select_related("user").filter(
        user__is_active=True
    ).order_by("user__last_name", "user__first_name")
    forms = [
        {"key": f.key or f.workflow_type, "label": f.display_name}
        for f in FormDefinition.objects.filter(
            is_active=True,
            purpose__in=[
                FormDefinition.PURPOSE_WORKFLOW,
                FormDefinition.PURPOSE_BOTH,
            ],
        ).order_by("name", "workflow_type")
    ]
    # Deduplicate form keys (multiple versions may be active historically)
    seen_forms = {}
    for f in forms:
        seen_forms[f["key"]] = f
    forms = list(seen_forms.values())

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        trigger = request.POST.get("trigger", "").strip()
        form_key = request.POST.get("form_key", "").strip()
        try:
            steps = json.loads(request.POST.get("steps_json", "[]"))
        except json.JSONDecodeError:
            messages.error(request, "Invalid workflow data. Please try again.")
            return redirect("core:workflow_editor_edit", key=key)

        errors = validate_workflow_definition(name, trigger, form_key, steps)
        if errors:
            for err in errors[:5]:
                messages.error(request, err)
            return redirect("core:workflow_editor_edit", key=key)

        workflow.is_active = False
        workflow.save(update_fields=["is_active"])
        WorkflowDefinition.objects.create(
            key=key,
            name=name,
            description=description,
            trigger=trigger,
            form_key=form_key,
            version=workflow.version + 1,
            steps=steps,
            is_active=True,
            created_by=request.user,
        )
        messages.success(request, "Workflow saved as new version.")
        return redirect("core:workflow_editor_list")

    staff_json = [
        {
            "id": sp.user_id,
            "name": sp.user.get_full_name() or sp.user.username,
        }
        for sp in staff_users
    ]
    role_choices = [
        {"id": role_key, "label": label}
        for role_key, label in WorkflowRoleConfig.ROLE_KEYS
    ]

    return render(
        request,
        "core/workflow_editor_edit.html",
        {
            "workflow": workflow,
            "is_system": key in SYSTEM_WORKFLOW_KEYS,
            "step_types": STEP_TYPES,
            "triggers": TRIGGERS,
            "actions_json": ACTION_CHOICES,
            "captures_json": CAPTURE_CHOICES,
            "email_to_modes_json": EMAIL_TO_MODES,
            "email_importance_json": EMAIL_IMPORTANCE,
            "assignee_modes_json": ASSIGNEE_MODES,
            "wait_units_json": WAIT_UNITS,
            "wait_from_modes_json": WAIT_FROM_MODES,
            "show_prior_modes_json": SHOW_PRIOR_MODES,
            "role_choices_json": role_choices,
            "staff_json": staff_json,
            "forms": forms,
            "forms_json": forms,
            "initial": {
                "steps": with_decision_email_defaults(key, workflow.steps),
            },
            "email_placeholder_help": EMAIL_PLACEHOLDER_HELP,
        },
    )


@admin_required
def users_access(request):
    from django.contrib.auth import get_user_model

    User = get_user_model()

    if request.method == "POST":
        updated = 0
        for user in User.objects.select_related("staffprofile").all():
            changed = False
            profile, _ = StaffProfile.objects.get_or_create(user=user)

            new_active = request.POST.get(f"active_{user.pk}") == "on"
            if user.id != request.user.id and new_active != user.is_active:
                user.is_active = new_active
                user.save(update_fields=["is_active"])
                changed = True

            new_staff = request.POST.get(f"portal_admin_{user.pk}") == "on"
            if not user.is_superuser and new_staff != user.is_staff:
                user.is_staff = new_staff
                user.save(update_fields=["is_staff"])
                changed = True

            flag_updates = []
            for field, posted_name in (
                ("is_policy_author", "policy_author"),
                ("can_manage_rtw", "rtw"),
                ("can_manage_absence", "absence"),
                ("can_manage_probation", "probation"),
                ("can_view_staff_records", "staff_records"),
            ):
                posted = request.POST.get(f"{posted_name}_{user.pk}") == "on"
                if posted != bool(getattr(profile, field)):
                    setattr(profile, field, posted)
                    flag_updates.append(field)
            if flag_updates:
                profile.save(update_fields=flag_updates)
                changed = True

            aid_raw = request.POST.get(f"arbor_{user.pk}", "").strip()
            if aid_raw == "":
                new_aid = None
            elif aid_raw.isdigit():
                new_aid = int(aid_raw)
            else:
                new_aid = profile.arbor_staff_id

            if new_aid != profile.arbor_staff_id:
                if new_aid is not None and StaffProfile.objects.filter(
                    arbor_staff_id=new_aid
                ).exclude(pk=profile.pk).exists():
                    messages.warning(
                        request,
                        f"Skipped Arbor ID {new_aid} for "
                        f"{user.get_full_name() or user.username} — already in use.",
                    )
                else:
                    profile.arbor_staff_id = new_aid
                    profile.save(update_fields=["arbor_staff_id"])
                    changed = True

            if changed:
                updated += 1

        messages.success(request, f"Updated {updated} user(s).")
        return redirect("core:users_access")

    users = User.objects.select_related("staffprofile").order_by(
        "-is_active", "last_name", "first_name", "username"
    )
    rows = build_user_access_rows(users)

    return render(
        request,
        "core/users_access.html",
        {
            "rows": rows,
            "active_count": sum(1 for r in rows if r["user"].is_active),
            "total_count": len(rows),
            "linked_count": sum(1 for r in rows if r["link_status"] == "linked"),
        },
    )


@admin_required
def form_editor_list(request):
    kind = (request.GET.get("kind") or "all").strip().lower()
    if kind not in {"all", "workflow", "policy"}:
        kind = "all"

    forms = list(
        FormDefinition.objects.filter(is_active=True).order_by("name", "workflow_type")
    )
    if kind == "workflow":
        forms = [f for f in forms if f.is_workflow_form]
    elif kind == "policy":
        forms = [f for f in forms if f.is_policy_form]

    return render(
        request,
        "core/form_editor_list.html",
        {
            "forms": forms,
            "kind": kind,
            "purpose_choices": FormDefinition.PURPOSE_CHOICES,
        },
    )


def _unique_form_key(base, purpose="policy"):
    """Return a slug key not already used by any FormDefinition lineage."""
    from django.utils.text import slugify

    slug = slugify(base) or "form"
    if purpose == FormDefinition.PURPOSE_POLICY:
        prefix = "policy_"
    else:
        prefix = "form_"
    if not slug.startswith(prefix):
        slug = f"{prefix}{slug}"
    candidate = slug[:80]
    n = 2
    while FormDefinition.objects.filter(key=candidate).exists():
        suffix = f"_{n}"
        candidate = f"{slug[: 80 - len(suffix)]}{suffix}"
        n += 1
    return candidate


def _parse_form_purpose(raw):
    purpose = (raw or "").strip().lower()
    allowed = {c[0] for c in FormDefinition.PURPOSE_CHOICES}
    return purpose if purpose in allowed else FormDefinition.PURPOSE_POLICY


@admin_required
@require_POST
def form_editor_create(request):
    """Create a new form (policy, workflow, or both)."""
    name = (request.POST.get("name") or "").strip()
    if not name:
        messages.error(request, "Enter a name for the new form.")
        return redirect("core:form_editor_list")

    purpose = _parse_form_purpose(request.POST.get("purpose"))
    from workflows.signals import DEFAULT_CUSTOM_FORM, DEFAULT_POLICY_QUIZ_FORM

    if purpose == FormDefinition.PURPOSE_WORKFLOW:
        workflow_type = "custom"
        schema = list(DEFAULT_CUSTOM_FORM)
    else:
        # Policy or both — quiz-capable schema and type
        workflow_type = "policy_quiz"
        schema = list(DEFAULT_POLICY_QUIZ_FORM)

    is_staff_form = (
        purpose != FormDefinition.PURPOSE_POLICY
        and request.POST.get("is_staff_form") == "on"
    )

    key = _unique_form_key(name, purpose=purpose)
    form_def = FormDefinition.objects.create(
        key=key,
        name=name[:120],
        purpose=purpose,
        workflow_type=workflow_type,
        version=1,
        schema=schema,
        is_active=True,
        is_staff_form=is_staff_form,
        created_by=request.user,
    )
    messages.success(request, f"Created “{form_def.display_name}”.")
    return redirect("core:form_editor_edit", pk=form_def.pk)


@admin_required
def form_editor_edit(request, pk):
    form_def = FormDefinition.objects.filter(pk=pk).first()
    if not form_def:
        messages.error(request, "Form not found.")
        return redirect("core:form_editor_list")
    if not form_def.is_active:
        active = FormDefinition.get_active_by_key(form_def.key)
        if active:
            return redirect("core:form_editor_edit", pk=active.pk)
        messages.error(request, "That form version is no longer active.")
        return redirect("core:form_editor_list")

    if request.method == "POST":
        name = (request.POST.get("name") or "").strip() or form_def.display_name
        purpose = _parse_form_purpose(request.POST.get("purpose"))
        # Keep system form types (rtw / planned_absence); adjust others with purpose
        workflow_type = form_def.workflow_type
        if workflow_type not in {"rtw", "planned_absence"}:
            workflow_type = (
                "custom"
                if purpose == FormDefinition.PURPOSE_WORKFLOW
                else "policy_quiz"
            )
        try:
            schema = json.loads(request.POST.get("schema_json", "[]"))
        except json.JSONDecodeError:
            messages.error(request, "Invalid form data. Please try again.")
            return redirect("core:form_editor_edit", pk=form_def.pk)

        validation_errors = validate_form_schema(
            schema,
            allowed_filled_by=allowed_filled_by_ids(workflow_type),
        )
        if validation_errors:
            for err in validation_errors[:5]:
                messages.error(request, err)
            return redirect("core:form_editor_edit", pk=form_def.pk)

        for field in schema:
            if isinstance(field, dict) and "filled_by" in field:
                field["filled_by"] = serialize_filled_by(field.get("filled_by"))

        is_staff_form = (
            purpose != FormDefinition.PURPOSE_POLICY
            and request.POST.get("is_staff_form") == "on"
        )

        form_def.is_active = False
        form_def.save(update_fields=["is_active"])
        new_form = FormDefinition.objects.create(
            key=form_def.key,
            name=name[:120],
            purpose=purpose,
            workflow_type=workflow_type,
            version=form_def.version + 1,
            schema=schema,
            is_active=True,
            is_staff_form=is_staff_form,
            created_by=request.user,
        )
        messages.success(request, "Form saved as new version.")
        return redirect("core:form_editor_edit", pk=new_form.pk)

    schema_json = json.dumps(form_def.schema, indent=2)
    share_url = None
    if form_def.appears_on_staff_forms:
        share_url = request.build_absolute_uri(
            reverse("staff_forms:fill", kwargs={"key": form_def.key})
        )
    return render(
        request,
        "core/form_editor_edit.html",
        {
            "form_def": form_def,
            "schema_json": schema_json,
            "field_types": FIELD_TYPES,
            "filled_by_choices": filled_by_choices_for_form(form_def.workflow_type),
            "is_quiz": form_def.is_quiz,
            "purpose_choices": FormDefinition.PURPOSE_CHOICES,
            "share_url": share_url,
        },
    )


@admin_required
def arbor_import_staff(request):
    client, err = get_arbor_client()
    if err:
        messages.error(request, err)
        return redirect("core:arbor_settings")

    if request.method == "POST":
        from django.contrib.auth import get_user_model

        User = get_user_model()
        created = updated = emails_set = 0
        try:
            staff_list = client.fetch_staff()
        except Exception as exc:
            messages.error(request, f"Failed to fetch staff: {exc}")
            return redirect("core:arbor_import_staff")

        for member in staff_list:
            arbor_id = int(member["id"])
            person = member.get("person") or {}
            first = (
                person.get("preferredFirstName")
                or person.get("legalFirstName")
                or ""
            )
            last = person.get("legalLastName") or ""
            email = staff_email_from_arbor(member)

            profile = StaffProfile.objects.filter(arbor_staff_id=arbor_id).first()
            if profile:
                user = profile.user
                changed = []
                if first and user.first_name != first:
                    user.first_name = first
                    changed.append("first_name")
                if last and user.last_name != last:
                    user.last_name = last
                    changed.append("last_name")
                if email and (user.email or "").strip() != email:
                    user.email = email
                    changed.append("email")
                    emails_set += 1
                if changed:
                    user.save(update_fields=[*changed])
                updated += 1
            else:
                username = f"stf_{arbor_id}"
                user, user_created = User.objects.get_or_create(
                    username=username,
                    defaults={
                        "first_name": first,
                        "last_name": last,
                        "email": email,
                    },
                )
                if user_created:
                    if email:
                        emails_set += 1
                elif email and (user.email or "").strip() != email:
                    user.email = email
                    user.save(update_fields=["email"])
                    emails_set += 1
                StaffProfile.objects.get_or_create(
                    user=user,
                    defaults={"arbor_staff_id": arbor_id},
                )
                created += 1

        ArborSyncLog.objects.create(
            operation="import_staff",
            direction="read",
            attempted=len(staff_list),
            succeeded=created + updated,
            details={
                "created": created,
                "updated": updated,
                "emails_set": emails_set,
            },
        )
        messages.success(
            request,
            f"Staff import complete — {created} created, {updated} updated"
            f"{f', {emails_set} email addresses set' if emails_set else ''}.",
        )
        return redirect("core:arbor_import_staff")

    return render(request, "core/arbor_import_staff.html")
