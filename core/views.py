import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.arbor import get_arbor_client
from core.decorators import admin_required
from core.models import (
    ArborSettings,
    ArborSyncLog,
    EmailSettings,
    PortalSettings,
    SSOSettings,
    WorkflowRoleConfig,
)
from core.sso import bootstrap_sso_from_env, get_callback_urls, sync_social_apps
from core.user_access import build_user_access_rows
from staff.models import StaffProfile
from workflows.form_schema import FIELD_TYPES, validate_form_schema
from workflows.models import FormDefinition, WorkflowDefinition
from workflows.workflow_schema import (
    ACTION_CHOICES,
    CAPTURE_CHOICES,
    EMAIL_IMPORTANCE,
    EMAIL_TO_MODES,
    STEP_TYPES,
    TRIGGERS,
    validate_workflow_definition,
)


@login_required
def dashboard(request):
    from workflows.models import PlannedAbsenceRequest, ReturnToWorkRecord
    from workflows.views import (
        _can_bm_review,
        _can_head_review,
        _can_rtw_review,
        _bm_review_ui,
        _head_review_ui,
        _rtw_review_ui,
    )

    my_requests = PlannedAbsenceRequest.objects.filter(requester=request.user)[:5]
    awaiting_evidence = PlannedAbsenceRequest.objects.filter(
        requester=request.user,
        status="awaiting_evidence",
    )[:10]

    pending_tasks = []

    if _can_bm_review(request.user):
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

    if _can_head_review(request.user):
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

    if _can_rtw_review(request.user):
        step_label = _rtw_review_ui()["step_label"]
        for record in ReturnToWorkRecord.objects.filter(
            status="pending_review"
        ).select_related("absence_snapshot")[:10]:
            pending_tasks.append(
                {
                    "step_label": step_label,
                    "who": record.absence_snapshot.staff_name,
                    "summary": record.absence_snapshot.category or "Return to work",
                    "url_name": "workflows:rtw_review",
                    "pk": record.pk,
                }
            )

    return render(
        request,
        "core/dashboard.html",
        {
            "my_requests": my_requests,
            "pending_tasks": pending_tasks,
            "task_count": len(pending_tasks),
            "awaiting_evidence": awaiting_evidence,
            "is_hr_admin": request.user.is_staff,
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
def portal_settings_view(request):
    cfg = PortalSettings.load()
    if request.method == "POST":
        cfg.office_phone = request.POST.get("office_phone", "").strip()
        cfg.save()
        messages.success(request, "Portal settings saved.")
        return redirect("core:portal_settings")
    return render(request, "core/portal_settings.html", {"portal": cfg})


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


@admin_required
def workflow_editor_list(request):
    workflows = list(
        WorkflowDefinition.objects.filter(is_active=True).order_by("name")
    )
    for wf in workflows:
        meta = TRIGGERS.get(wf.trigger, {})
        wf.trigger_label = meta.get("label", wf.trigger)
    return render(
        request,
        "core/workflow_editor_list.html",
        {"workflows": workflows},
    )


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
        {"key": f.workflow_type, "label": f.get_workflow_type_display()}
        for f in FormDefinition.objects.filter(is_active=True).order_by("workflow_type")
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

    return render(
        request,
        "core/workflow_editor_edit.html",
        {
            "workflow": workflow,
            "step_types": STEP_TYPES,
            "triggers": TRIGGERS,
            "actions_json": ACTION_CHOICES,
            "captures_json": CAPTURE_CHOICES,
            "email_to_modes_json": EMAIL_TO_MODES,
            "email_importance_json": EMAIL_IMPORTANCE,
            "staff_json": staff_json,
            "forms": forms,
            "forms_json": forms,
            "initial": {
                "steps": workflow.steps,
            },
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
    forms = FormDefinition.objects.order_by("workflow_type", "-version")
    return render(request, "core/form_editor_list.html", {"forms": forms})


@admin_required
def form_editor_edit(request, workflow_type):
    form_def = FormDefinition.get_active(workflow_type)
    if not form_def:
        messages.error(request, "No form found for this workflow.")
        return redirect("core:form_editor_list")

    if request.method == "POST":
        try:
            schema = json.loads(request.POST.get("schema_json", "[]"))
        except json.JSONDecodeError:
            messages.error(request, "Invalid form data. Please try again.")
            return redirect("core:form_editor_edit", workflow_type=workflow_type)

        validation_errors = validate_form_schema(schema)
        if validation_errors:
            for err in validation_errors[:5]:
                messages.error(request, err)
            return redirect("core:form_editor_edit", workflow_type=workflow_type)

        form_def.is_active = False
        form_def.save(update_fields=["is_active"])
        FormDefinition.objects.create(
            workflow_type=workflow_type,
            version=form_def.version + 1,
            schema=schema,
            is_active=True,
            created_by=request.user,
        )
        messages.success(request, "Form saved as new version.")
        return redirect("core:form_editor_list")

    schema_json = json.dumps(form_def.schema, indent=2)
    return render(
        request,
        "core/form_editor_edit.html",
        {
            "form_def": form_def,
            "schema_json": schema_json,
            "field_types": FIELD_TYPES,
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
        created = updated = 0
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
            display = member.get("displayName") or f"{first} {last}".strip()
            # Email is not available on Person in Arbor GraphQL for our API scope;
            # staff are matched to Microsoft SSO via Entra employeeId (Stf_<id>).

            profile = StaffProfile.objects.filter(arbor_staff_id=arbor_id).first()
            if profile:
                user = profile.user
                if first:
                    user.first_name = first
                if last:
                    user.last_name = last
                user.save()
                updated += 1
            else:
                username = f"stf_{arbor_id}"
                user, _ = User.objects.get_or_create(
                    username=username,
                    defaults={
                        "first_name": first,
                        "last_name": last,
                    },
                )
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
            details={"created": created, "updated": updated},
        )
        messages.success(
            request,
            f"Staff import complete — {created} created, {updated} updated.",
        )
        return redirect("core:arbor_import_staff")

    return render(request, "core/arbor_import_staff.html")
