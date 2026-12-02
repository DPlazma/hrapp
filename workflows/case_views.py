"""Views for generic workflow cases (probation etc.)."""

from datetime import date

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from staff.access import can_manage_probation
from staff.models import StaffProfile
from workflows.engine import (
    EngineError,
    active_steps_for_user,
    cancel_case,
    complete_form_step,
    complete_review_step,
    get_form_def_for_step,
    prior_form_packs,
    start_case,
    user_can_complete_step,
)
from workflows.form_renderer import answer_rows_from_schema, build_bound_form
from workflows.models import WorkflowCase, WorkflowStartSuggestion, WorkflowStepInstance
from workflows.probation import track_choices
from workflows.views import _can_head_review

User = get_user_model()


def _hr_required(view_func):
    @login_required
    def wrapper(request, *args, **kwargs):
        if not can_manage_probation(request.user):
            messages.error(request, "You do not have permission for this.")
            return redirect("core:dashboard")
        return view_func(request, *args, **kwargs)

    return wrapper


def _can_view_case(user, case):
    if not user.is_authenticated:
        return False
    if can_manage_probation(user):
        return True
    if case.subject_user_id == user.pk:
        return True
    if case.steps.filter(assignee=user).exists():
        return True
    return _can_head_review(user)


@_hr_required
def case_list(request):
    status = (request.GET.get("status") or "open").strip()
    qs = WorkflowCase.objects.select_related("subject_user").order_by("-created_at")
    if status == "open":
        qs = qs.filter(status=WorkflowCase.STATUS_OPEN)
    elif status == "completed":
        qs = qs.filter(status=WorkflowCase.STATUS_COMPLETED)
    elif status == "cancelled":
        qs = qs.filter(status=WorkflowCase.STATUS_CANCELLED)
    return render(
        request,
        "workflows/case_list.html",
        {"cases": qs[:100], "status": status},
    )


@login_required
def case_detail(request, pk):
    case = get_object_or_404(
        WorkflowCase.objects.select_related("subject_user", "subject_user__staffprofile"),
        pk=pk,
    )
    if not _can_view_case(request.user, case):
        messages.error(request, "You do not have access to this case.")
        return redirect("core:dashboard")

    steps = list(case.steps.select_related("assignee", "completed_by").order_by("sort_order"))
    active = next(
        (s for s in steps if s.status == WorkflowStepInstance.STATUS_ACTIVE),
        None,
    )
    form = None
    form_blocks = None
    form_def = None
    can_act = False
    if active and user_can_complete_step(request.user, active):
        can_act = True
        if active.step_type == "form":
            form_def = get_form_def_for_step(active)
            if form_def:
                form, form_blocks = build_bound_form(
                    form_def.schema or [], filled_by="staff"
                )

    packs = []
    for pack in prior_form_packs(case, for_step=active):
        packs.append(
            {
                "step": pack["step"],
                "rows": answer_rows_from_schema(pack["schema"], pack["answers"])
                if pack.get("show_answers")
                else [],
                "decision": pack.get("decision"),
                "show_answers": pack.get("show_answers"),
            }
        )

    return render(
        request,
        "workflows/case_detail.html",
        {
            "case": case,
            "steps": steps,
            "active": active,
            "can_act": can_act,
            "form": form,
            "form_blocks": form_blocks,
            "form_def": form_def,
            "packs": packs,
            "is_hr": can_manage_probation(request.user),
        },
    )


@login_required
@require_POST
def case_complete_form(request, pk, step_id):
    case = get_object_or_404(WorkflowCase, pk=pk)
    step = get_object_or_404(case.steps, step_id=step_id)
    form_def = get_form_def_for_step(step)
    if not form_def:
        messages.error(request, "No form is configured for this step.")
        return redirect("workflows:case_detail", pk=case.pk)

    form, form_blocks = build_bound_form(
        form_def.schema or [], filled_by="staff", data=request.POST
    )
    if not form.is_valid():
        messages.error(request, "Please complete all required fields.")
        return redirect("workflows:case_detail", pk=case.pk)

    try:
        complete_form_step(
            case, step, user=request.user, answers=form.cleaned_data, form_def=form_def
        )
    except EngineError as exc:
        messages.error(request, str(exc))
        return redirect("workflows:case_detail", pk=case.pk)

    messages.success(request, f"Submitted “{step.label}”.")
    return redirect("workflows:case_detail", pk=case.pk)


@login_required
@require_POST
def case_complete_review(request, pk, step_id):
    case = get_object_or_404(WorkflowCase, pk=pk)
    step = get_object_or_404(case.steps, step_id=step_id)
    action = (request.POST.get("action") or "").strip()
    notes = (request.POST.get("notes") or "").strip()
    try:
        complete_review_step(
            case, step, user=request.user, action=action, notes=notes
        )
    except EngineError as exc:
        messages.error(request, str(exc))
        return redirect("workflows:case_detail", pk=case.pk)

    messages.success(request, f"Recorded decision on “{step.label}”.")
    return redirect("workflows:case_detail", pk=case.pk)


@_hr_required
@require_POST
def case_cancel(request, pk):
    case = get_object_or_404(WorkflowCase, pk=pk)
    reason = (request.POST.get("reason") or "").strip()
    cancel_case(case, user=request.user, reason=reason)
    messages.info(request, "Case cancelled.")
    return redirect("workflows:case_list")


@_hr_required
def case_start_probation(request, user_id):
    profile = get_object_or_404(
        StaffProfile.objects.select_related(
            "user", "line_manager", "pathway_lead"
        ),
        user_id=user_id,
    )
    staff_users = (
        User.objects.filter(is_active=True)
        .order_by("last_name", "first_name", "username")
    )
    from workflows.workflow_schema import get_workflow_steps, start_assignee_slots

    slots = start_assignee_slots(get_workflow_steps("probation"))
    suggestion_id = (request.GET.get("suggestion") or request.POST.get("suggestion") or "").strip()

    # Prefill from profile for known slot keys
    slot_defaults = {
        "line_manager": profile.line_manager_id,
        "pathway_lead": profile.pathway_lead_id,
    }
    for slot in slots:
        slot["selected_id"] = slot_defaults.get(slot["key"])

    if request.method == "POST":
        start_raw = (request.POST.get("start_date") or "").strip()
        track = (request.POST.get("track") or profile.probation_track or "6_6").strip()
        try:
            start_date = date.fromisoformat(start_raw) if start_raw else (
                profile.probation_start_date or timezone.localdate()
            )
        except ValueError:
            messages.error(request, "Enter a valid start date.")
            return redirect("workflows:case_start_probation", user_id=user_id)

        start_assignees = {}
        for slot in slots:
            raw = (request.POST.get(f"start_slot_{slot['key']}") or "").strip()
            if raw.isdigit():
                start_assignees[slot["key"]] = int(raw)

        # Keep profile in sync for common roles
        if "line_manager" in start_assignees:
            profile.line_manager_id = start_assignees["line_manager"]
        if "pathway_lead" in start_assignees:
            profile.pathway_lead_id = start_assignees["pathway_lead"]
        profile.probation_start_date = start_date
        profile.probation_track = track
        profile.save()

        meta = {}
        if suggestion_id.isdigit():
            meta["from_suggestion_id"] = int(suggestion_id)

        try:
            case = start_case(
                workflow_key="probation",
                subject_user=profile.user,
                start_date=start_date,
                track=track,
                created_by=request.user,
                meta=meta or None,
                start_assignees=start_assignees,
            )
        except EngineError as exc:
            messages.error(request, str(exc))
            return redirect(
                f"{request.path}?suggestion={suggestion_id}" if suggestion_id else request.path
            )

        if suggestion_id.isdigit():
            suggestion = WorkflowStartSuggestion.objects.filter(pk=int(suggestion_id)).first()
            if suggestion and suggestion.status == WorkflowStartSuggestion.STATUS_PENDING:
                suggestion.status = WorkflowStartSuggestion.STATUS_STARTED
                suggestion.resolved_at = timezone.now()
                suggestion.resolved_by = request.user
                suggestion.resulting_case = case
                suggestion.save(
                    update_fields=[
                        "status",
                        "resolved_at",
                        "resolved_by",
                        "resulting_case",
                    ]
                )

        messages.success(
            request,
            f"Started probation for {profile.user.get_full_name() or profile.user.username}.",
        )
        return redirect("workflows:case_detail", pk=case.pk)

    return render(
        request,
        "workflows/case_start_probation.html",
        {
            "profile": profile,
            "staff_user": profile.user,
            "track_choices": track_choices(),
            "staff_users": staff_users,
            "default_start": profile.probation_start_date or timezone.localdate(),
            "start_slots": slots,
            "suggestion_id": suggestion_id,
        },
    )


@_hr_required
def hr_inbox(request):
    suggestions = (
        WorkflowStartSuggestion.objects.filter(
            status=WorkflowStartSuggestion.STATUS_PENDING
        )
        .select_related("subject_user")
        .order_by("-created_at")[:100]
    )
    return render(
        request,
        "workflows/hr_inbox.html",
        {"suggestions": suggestions},
    )


@_hr_required
@require_POST
def hr_inbox_dismiss(request, pk):
    suggestion = get_object_or_404(WorkflowStartSuggestion, pk=pk)
    suggestion.status = WorkflowStartSuggestion.STATUS_DISMISSED
    suggestion.resolved_at = timezone.now()
    suggestion.resolved_by = request.user
    suggestion.save(
        update_fields=["status", "resolved_at", "resolved_by"]
    )
    messages.info(request, "Dismissed.")
    return redirect("workflows:hr_inbox")


@_hr_required
def hr_inbox_start(request, pk):
    """Send HR to the start form so they can pick line manager / pathway lead."""
    suggestion = get_object_or_404(
        WorkflowStartSuggestion.objects.select_related("subject_user"),
        pk=pk,
    )
    url = reverse(
        "workflows:case_start_probation",
        kwargs={"user_id": suggestion.subject_user_id},
    )
    return redirect(f"{url}?suggestion={suggestion.pk}")


def my_case_tasks(user):
    """Helper for dashboard / my_tasks."""
    return list(active_steps_for_user(user)[:20])
