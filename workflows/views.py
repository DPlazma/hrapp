from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import WorkflowRoleConfig
from workflows.arbor_writeback import (
    ARBOR_CONFLICT_ADD,
    ARBOR_CONFLICT_MODES,
    ARBOR_CONFLICT_OVERWRITE,
    ARBOR_CONFLICT_SKIP,
    category_name_for_id,
    default_arbor_category_id,
    fetch_arbor_categories_for_ui,
    find_overlapping_arbor_absences,
    parse_form_datetime,
    portal_absence_types,
    write_planned_absence_to_arbor,
)
from workflows.attachments import save_uploaded_files
from workflows.absence_stats import absence_context_for_rtw
from workflows.form_renderer import (
    answer_rows_from_schema,
    answer_sections_for_record,
    build_bound_form,
)
from workflows.form_schema import staff_filled_by_values, step_filled_by_values
from workflows.models import (
    AbsenceAttachment,
    FormDefinition,
    FormSubmission,
    PlannedAbsenceRequest,
    ReturnToWorkRecord,
)
from workflows.notifications import (
    notify_planned_absence_approved,
    notify_planned_absence_declined,
    notify_planned_absence_evidence_requested,
    notify_planned_absence_evidence_submitted,
    notify_planned_absence_forwarded,
    notify_planned_absence_submitted,
    notify_rtw_closed,
    notify_rtw_escalated,
    notify_rtw_reminder,
    notify_rtw_submitted,
    safe_notify,
    user_email,
)
from staff.access import can_manage_absence, can_manage_rtw
from workflows.workflow_schema import get_review_config


def _user_has_role(user, role_key):
    try:
        cfg = WorkflowRoleConfig.objects.get(role_key=role_key)
    except WorkflowRoleConfig.DoesNotExist:
        return False
    return user in (cfg.assigned_user, cfg.backup_user)


def _user_is_covering_role(user, role_key):
    """True when this user is the live cover for a workflow role (absence-aware)."""
    from workflows.absence_status import pick_covering_user

    try:
        cfg = WorkflowRoleConfig.objects.get(role_key=role_key)
    except WorkflowRoleConfig.DoesNotExist:
        return False
    covering = pick_covering_user(cfg.assigned_user, cfg.backup_user)
    return bool(covering and covering.pk == user.pk)


def _involved_in_step(user, workflow_key, step_id, *role_keys, active_only=False):
    """True when this person is assigned to the step, not merely allowed to open it.

    With ``active_only=True`` (task lists / dashboards), the backup only counts
    while the primary is away. Permissions to act still use the named pair.
    """
    from workflows.models import WorkflowDefinition
    from workflows.workflow_schema import (
        find_step,
        user_is_active_on_step,
        user_is_named_on_step,
    )

    wf = WorkflowDefinition.get_active(workflow_key)
    step = find_step(wf, step_id) if wf else None
    if step:
        if active_only and user_is_active_on_step(user, step):
            return True
        if not active_only and user_is_named_on_step(user, step):
            return True
    if active_only:
        return any(_user_is_covering_role(user, key) for key in role_keys)
    return any(_user_has_role(user, key) for key in role_keys)


def _can_bm_review(user):
    """Act on BM review — named on the step / role only, not Absence permission."""
    return _involved_in_step(
        user, "planned_absence", "bm_review", "business_manager", "deputy_head"
    )


def _can_head_review(user):
    """Act on Head approval — named on the step / role only, not Absence permission."""
    return _involved_in_step(
        user, "planned_absence", "head_approval", "head_teacher"
    )


def _can_rtw_review(user):
    return can_manage_rtw(user) or _involved_in_step(
        user, "rtw", "rtw_review", "rtw_reviewer"
    )


def _can_rtw_bm(user):
    return can_manage_rtw(user) or _involved_in_step(
        user, "rtw", "bm_meeting", "business_manager"
    )


def _rtw_is_subject(user, record):
    return bool(user and record.staff_user_id and record.staff_user_id == user.id)


def _rtw_review_step_id(record):
    if record.status == "escalated":
        return "bm_meeting"
    return "rtw_review"


def _rtw_step_def(step_id):
    from workflows.models import WorkflowDefinition
    from workflows.workflow_schema import find_step

    wf = WorkflowDefinition.get_active("rtw")
    return find_step(wf, step_id) if wf else None


def _rtw_covers_record(user, record):
    """
    True when this user should see/action the RTW in their queue.

    The staff member the record is about is never the covering reviewer —
    that promotes the backup even when the primary is in school.
    """
    if not user or not record:
        return False
    if _rtw_is_subject(user, record):
        return False
    from workflows.workflow_schema import active_user_ids_for_step

    step = _rtw_step_def(_rtw_review_step_id(record))
    if not step:
        return False
    return user.pk in set(
        active_user_ids_for_step(step, exclude_user=record.staff_user)
    )


def _rtw_self_review_conflict(user, record):
    """
    When the staff member is also a reviewer for this RTW step.

    Returns a context dict for the conflict UI, or None if they may act.
    """
    if not _rtw_is_subject(user, record):
        return None
    if record.status not in {"pending_review", "escalated"}:
        return None

    from workflows.workflow_schema import suggested_alternate_for_subject

    step_id = _rtw_review_step_id(record)
    step = _rtw_step_def(step_id)
    alternate = suggested_alternate_for_subject(step, record.staff_user) if step else None
    alternate_name = ""
    if alternate:
        alternate_name = alternate.get_full_name() or alternate.username
    return {
        "is_self_review": True,
        "step_id": step_id,
        "alternate": alternate,
        "alternate_name": alternate_name,
    }


def _can_view_request(user, req):
    if req.requester_id == user.id:
        return True
    if can_manage_absence(user):
        return True
    return _can_bm_review(user) or _can_head_review(user)


def _absence_types():
    return portal_absence_types()


def _planned_absence_answer_rows(req):
    """Staff answers from the extra planned-absence questions."""
    if not req.form_submission_id:
        return []
    submission = req.form_submission
    schema = []
    if submission.form_definition_id:
        schema = submission.form_definition.schema or []
    if not schema:
        form_def = FormDefinition.get_active("planned_absence")
        schema = (form_def.schema if form_def else []) or []
    return answer_rows_from_schema(
        schema,
        submission.answers or {},
        filled_by=staff_filled_by_values("planned_absence"),
    )


def _apply_bm_capture(req, post, review, categories=None):
    if review.get("show_arbor_category"):
        _apply_arbor_category(req, post, categories or [])
    if review["show_cover_required"]:
        req.cover_required = post.get("cover_required") == "on"
    if review["show_comments"]:
        req.bm_comments = post.get("bm_comments", "").strip()


def _apply_arbor_category(req, post, categories):
    cid = (post.get("arbor_category_id") or "").strip()
    req.arbor_category_id = cid
    req.arbor_category_name = category_name_for_id(categories, cid) if cid else ""


def _require_arbor_category(req, review):
    if not review.get("show_arbor_category"):
        return True
    return bool((req.arbor_category_id or "").strip())


def _bm_review_ui():
    return get_review_config(
        "planned_absence",
        "bm_review",
        supported_actions={"forward", "decline", "escalate", "request_evidence"},
    )


def _head_review_ui():
    return get_review_config(
        "planned_absence",
        "head_approval",
        supported_actions={"approve", "decline", "request_evidence"},
    )


def _rtw_review_ui():
    return get_review_config(
        "rtw",
        "rtw_review",
        supported_actions={"close", "escalate"},
    )


def _rtw_bm_ui():
    return get_review_config(
        "rtw",
        "bm_meeting",
        supported_actions={"close", "further_action"},
    )


def _rtw_staff_name(record):
    if record.absence_snapshot_id and record.absence_snapshot.staff_name:
        return record.absence_snapshot.staff_name
    if record.staff_user_id:
        return record.staff_user.get_full_name() or record.staff_user.username
    return "Staff"


def _rtw_absence_summary(record):
    snap = record.absence_snapshot if record.absence_snapshot_id else None
    if not snap:
        return "Return to work"
    start = snap.start_datetime.strftime("%d %b %Y") if snap.start_datetime else ""
    end = snap.end_datetime.strftime("%d %b %Y") if snap.end_datetime else ""
    period = f"{start} – {end}".strip(" –")
    cat = snap.category_display
    return f"{period} — {cat}" if period else cat


def _rtw_waiting_days(record):
    """Days since absence ended (preferred) or since the RTW was created."""
    snap = record.absence_snapshot if record.absence_snapshot_id else None
    anchor = None
    if snap and snap.end_datetime:
        anchor = snap.end_datetime
    elif record.created_at:
        anchor = record.created_at
    if not anchor:
        return None
    now = timezone.now()
    if timezone.is_naive(anchor):
        anchor = timezone.make_aware(anchor, timezone.get_current_timezone())
    return max(0, (now.date() - anchor.date()).days)


def _rtw_form_schema(record):
    if record.form_submission_id and record.form_submission.form_definition_id:
        return record.form_submission.form_definition.schema or []
    form_def = FormDefinition.get_active("rtw")
    return (form_def.schema if form_def else []) or []


def _rtw_answer_rows(record):
    if not record.form_submission_id:
        return []
    schema = _rtw_form_schema(record)
    answers = record.form_submission.answers or {}
    return answer_rows_from_schema(
        schema, answers, filled_by=staff_filled_by_values("rtw")
    )


def _rtw_answer_sections(record):
    if not record.form_submission_id:
        return []
    return answer_sections_for_record(
        _rtw_form_schema(record),
        record.form_submission.answers or {},
        workflow_type="rtw",
    )


def _merge_rtw_answers(record, cleaned_data, form_def):
    """Merge step answers into the RTW form submission (create if needed)."""
    cleaned = dict(cleaned_data or {})
    if record.form_submission_id:
        submission = record.form_submission
        answers = dict(submission.answers or {})
        answers.update(cleaned)
        submission.answers = answers
        submission.save(update_fields=["answers"])
        return submission
    if not form_def or not cleaned:
        return None
    submission = FormSubmission.objects.create(
        form_definition=form_def,
        answers=cleaned,
        submitted_by=record.staff_user,
    )
    record.form_submission = submission
    record.save(update_fields=["form_submission", "updated_at"])
    return submission


@login_required
def request_time_off(request):
    form_def = FormDefinition.get_active("planned_absence")
    extra_form = None
    form_blocks = []

    if form_def:
        staff_roles = staff_filled_by_values("planned_absence")
        if request.method == "POST":
            extra_form, form_blocks = build_bound_form(
                form_def.schema, filled_by=staff_roles, data=request.POST
            )
        else:
            extra_form, form_blocks = build_bound_form(
                form_def.schema, filled_by=staff_roles
            )

    if request.method == "POST":
        start_raw = request.POST.get("start_date")
        end_raw = request.POST.get("end_date")
        absence_type = request.POST.get("absence_type", "").strip()
        reason = request.POST.get("reason", "").strip()

        try:
            start_date = parse_form_datetime(start_raw)
            end_date = parse_form_datetime(end_raw)
            parse_ok = True
        except ValueError:
            start_date = end_date = None
            parse_ok = False
            messages.error(request, "Please enter valid start and end date/times.")

        if start_date and end_date and end_date < start_date:
            messages.error(request, "End date/time must be after the start.")
            start_date = end_date = None

        if not start_date or not end_date or not absence_type:
            if parse_ok:
                messages.error(request, "Please fill in start, end, and absence type.")
        elif extra_form and not extra_form.is_valid():
            pass
        else:
            submission = None
            if extra_form and extra_form.is_valid():
                submission = FormSubmission.objects.create(
                    form_definition=form_def,
                    answers=extra_form.cleaned_data,
                    submitted_by=request.user,
                )

            req = PlannedAbsenceRequest.objects.create(
                requester=request.user,
                start_date=start_date,
                end_date=end_date,
                absence_type=absence_type,
                reason=reason,
                status="with_bm",
                form_submission=submission,
            )
            try:
                files = request.FILES.getlist("evidence")
                if files:
                    save_uploaded_files(req, request.user, files)
            except ValidationError as exc:
                messages.warning(
                    request,
                    f"Request submitted, but an attachment was skipped: {'; '.join(exc.messages)}",
                )
            messages.success(
                request,
                "Your request has been sent to the Business Manager.",
            )
            safe_notify(notify_planned_absence_submitted, req)
            return redirect("workflows:request_detail", pk=req.pk)

        return render(
            request,
            "workflows/request_time_off.html",
            {
                "extra_form": extra_form,
                "form_blocks": form_blocks,
                "absence_types": _absence_types(),
            },
        )

    return render(
        request,
        "workflows/request_time_off.html",
        {
            "extra_form": extra_form,
            "form_blocks": form_blocks,
            "absence_types": _absence_types(),
        },
    )


@login_required
def request_detail(request, pk):
    req = get_object_or_404(
        PlannedAbsenceRequest.objects.prefetch_related("attachments"),
        pk=pk,
    )
    if not _can_view_request(request.user, req):
        messages.error(request, "You do not have permission to view this request.")
        return redirect("core:dashboard")

    is_owner = req.requester_id == request.user.id
    can_add_evidence = is_owner and req.status == "awaiting_evidence"
    can_cancel = req.can_be_cancelled_by(request.user)
    can_retry_arbor = (
        _can_head_review(request.user) and req.status == "sync_failed"
    )

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        if action == "cancel" and can_cancel:
            req.status = "cancelled"
            req.save(update_fields=["status", "updated_at"])
            messages.success(request, "Your request has been cancelled.")
            return redirect("workflows:request_detail", pk=req.pk)

        if action == "retry_arbor" and can_retry_arbor:
            ok, result = write_planned_absence_to_arbor(req)
            if ok:
                req.status = "synced"
                if result and result != "Written to Arbor":
                    req.arbor_absence_id = result
                req.arbor_sync_error = ""
                req.save(
                    update_fields=[
                        "status",
                        "arbor_absence_id",
                        "arbor_sync_error",
                        "updated_at",
                    ]
                )
                messages.success(request, "Written to Arbor successfully.")
            else:
                req.arbor_sync_error = result
                req.save(update_fields=["arbor_sync_error", "updated_at"])
                messages.error(request, f"Arbor write failed: {result}")
            return redirect("workflows:request_detail", pk=req.pk)

        if can_add_evidence and action not in {"cancel", "retry_arbor"}:
            note = request.POST.get("evidence_note", "").strip()
            files = request.FILES.getlist("evidence")
            if not files:
                messages.error(request, "Please choose at least one file to upload.")
            else:
                try:
                    save_uploaded_files(req, request.user, files, note=note)
                except ValidationError as exc:
                    messages.error(request, "; ".join(exc.messages))
                else:
                    resume = req.evidence_resume_status or "with_bm"
                    if resume not in {"with_bm", "with_head"}:
                        resume = "with_bm"
                    req.status = resume
                    req.save(update_fields=["status", "updated_at"])
                    messages.success(
                        request,
                        "Evidence submitted — your request is back with the reviewer.",
                    )
                    safe_notify(notify_planned_absence_evidence_submitted, req)
                    return redirect("workflows:request_detail", pk=req.pk)

    return render(
        request,
        "workflows/request_detail.html",
        {
            "req": req,
            "is_owner": is_owner,
            "can_add_evidence": can_add_evidence,
            "can_cancel": can_cancel,
            "can_retry_arbor": can_retry_arbor,
            "can_review_bm": _can_bm_review(request.user) and req.status in {"submitted", "with_bm"},
            "can_review_head": _can_head_review(request.user) and req.status == "with_head",
            "bm_step_label": _bm_review_ui()["step_label"],
            "head_step_label": _head_review_ui()["step_label"],
            "answer_rows": _planned_absence_answer_rows(req),
        },
    )


@login_required
def attachment_download(request, pk):
    att = get_object_or_404(AbsenceAttachment.objects.select_related("request"), pk=pk)
    if not _can_view_request(request.user, att.request):
        raise Http404()
    try:
        return FileResponse(
            att.file.open("rb"),
            as_attachment=True,
            filename=att.original_name or att.file.name,
        )
    except FileNotFoundError as exc:
        raise Http404() from exc


@login_required
def my_tasks(request):
    """Inbox for steps this person is assigned to, plus their own forms."""
    tasks = []

    if _involved_in_step(
        request.user,
        "planned_absence",
        "bm_review",
        "business_manager",
        "deputy_head",
        active_only=True,
    ):
        bm_step = _bm_review_ui()
        for req in (
            PlannedAbsenceRequest.objects.filter(status__in=["submitted", "with_bm"])
            .select_related("requester")
            .prefetch_related("attachments")
        ):
            tasks.append(
                {
                    "kind": "planned_absence",
                    "step_label": bm_step["step_label"],
                    "who": req.requester.get_full_name() or req.requester.username,
                    "summary": f"{req.period_display()} — {req.absence_type}",
                    "badge": "Ready to review",
                    "badge_class": "text-bg-primary",
                    "url_name": "workflows:bm_review",
                    "pk": req.pk,
                    "attachment_count": req.attachments.count(),
                    "sort_at": req.updated_at,
                }
            )
        for req in PlannedAbsenceRequest.objects.filter(
            status="awaiting_evidence",
            evidence_resume_status="with_bm",
        ).select_related("requester"):
            tasks.append(
                {
                    "kind": "planned_absence",
                    "step_label": bm_step["step_label"],
                    "who": req.requester.get_full_name() or req.requester.username,
                    "summary": f"{req.period_display()} — {req.absence_type}",
                    "badge": "Waiting for evidence",
                    "badge_class": "text-bg-warning text-dark",
                    "url_name": "workflows:request_detail",
                    "pk": req.pk,
                    "attachment_count": 0,
                    "sort_at": req.updated_at,
                }
            )

    if _involved_in_step(
        request.user,
        "planned_absence",
        "head_approval",
        "head_teacher",
        active_only=True,
    ):
        head_step = _head_review_ui()
        for req in (
            PlannedAbsenceRequest.objects.filter(status="with_head")
            .select_related("requester")
            .prefetch_related("attachments")
        ):
            tasks.append(
                {
                    "kind": "planned_absence",
                    "step_label": head_step["step_label"],
                    "who": req.requester.get_full_name() or req.requester.username,
                    "summary": f"{req.period_display()} — {req.absence_type}",
                    "badge": "Ready to review",
                    "badge_class": "text-bg-primary",
                    "url_name": "workflows:head_review",
                    "pk": req.pk,
                    "attachment_count": req.attachments.count(),
                    "sort_at": req.updated_at,
                }
            )
        for req in PlannedAbsenceRequest.objects.filter(
            status="awaiting_evidence",
            evidence_resume_status="with_head",
        ).select_related("requester"):
            tasks.append(
                {
                    "kind": "planned_absence",
                    "step_label": head_step["step_label"],
                    "who": req.requester.get_full_name() or req.requester.username,
                    "summary": f"{req.period_display()} — {req.absence_type}",
                    "badge": "Waiting for evidence",
                    "badge_class": "text-bg-warning text-dark",
                    "url_name": "workflows:request_detail",
                    "pk": req.pk,
                    "attachment_count": 0,
                    "sort_at": req.updated_at,
                }
            )

    # Named reviewers enter the loop; per-record cover excludes the subject
    # so a backup takes over when the primary would be reviewing themselves.
    if _involved_in_step(request.user, "rtw", "rtw_review", "rtw_reviewer"):
        rtw_step = _rtw_review_ui()
        for record in ReturnToWorkRecord.objects.filter(
            status="pending_review"
        ).select_related("absence_snapshot", "staff_user"):
            if not _rtw_covers_record(request.user, record):
                continue
            tasks.append(
                {
                    "kind": "rtw",
                    "step_label": rtw_step["step_label"],
                    "who": _rtw_staff_name(record),
                    "summary": _rtw_absence_summary(record),
                    "badge": record.get_status_display(),
                    "badge_class": (
                        "text-bg-warning text-dark"
                        if record.was_escalated
                        else "text-bg-secondary"
                    ),
                    "url_name": "workflows:rtw_review",
                    "pk": record.pk,
                    "attachment_count": 0,
                    "sort_at": record.updated_at or record.created_at,
                }
            )

    if _involved_in_step(request.user, "rtw", "bm_meeting", "business_manager"):
        bm_rtw_step = _rtw_bm_ui()
        for record in ReturnToWorkRecord.objects.filter(
            status="escalated"
        ).select_related("absence_snapshot", "staff_user"):
            if not _rtw_covers_record(request.user, record):
                continue
            tasks.append(
                {
                    "kind": "rtw",
                    "step_label": bm_rtw_step["step_label"],
                    "who": _rtw_staff_name(record),
                    "summary": _rtw_absence_summary(record),
                    "badge": "Escalated",
                    "badge_class": "text-bg-warning text-dark",
                    "url_name": "workflows:rtw_review",
                    "pk": record.pk,
                    "attachment_count": 0,
                    "sort_at": record.updated_at or record.created_at,
                }
            )

    for record in ReturnToWorkRecord.pending_staff_due().filter(
        staff_user=request.user,
    ).select_related("absence_snapshot"):
        tasks.append(
            {
                "kind": "rtw",
                "step_label": "Your return-to-work form",
                "who": "You",
                "summary": _rtw_absence_summary(record),
                "badge": "Action needed",
                "badge_class": "text-bg-danger",
                "url_name": "workflows:rtw_complete",
                "pk": record.pk,
                "attachment_count": 0,
                "sort_at": record.updated_at or record.created_at,
            }
        )

    from workflows.case_views import my_case_tasks

    for step in my_case_tasks(request.user):
        tasks.append(
            {
                "kind": "case",
                "step_label": step.label,
                "who": (
                    step.case.subject_user.get_full_name()
                    or step.case.subject_user.username
                ),
                "summary": step.case.workflow_key,
                "badge": "Action needed",
                "badge_class": "text-bg-primary",
                "url_name": "workflows:case_detail",
                "pk": step.case_id,
                "attachment_count": 0,
                "sort_at": step.activated_at or step.due_at or timezone.now(),
            }
        )

    tasks.sort(key=lambda t: t["sort_at"] or timezone.now(), reverse=True)
    return render(request, "workflows/my_tasks.html", {"tasks": tasks})


@login_required
def bm_review_list(request):
    return redirect("workflows:my_tasks")


@login_required
def head_review_list(request):
    return redirect("workflows:my_tasks")


@login_required
def rtw_review_list(request):
    return redirect("workflows:my_tasks")


@login_required
def bm_review(request, pk):
    req = get_object_or_404(
        PlannedAbsenceRequest.objects.prefetch_related("attachments"),
        pk=pk,
    )
    if not _can_bm_review(request.user):
        messages.error(request, "You do not have permission to review this request.")
        return redirect("core:dashboard")
    if req.status not in {"submitted", "with_bm"}:
        if req.status == "with_head" and _can_head_review(request.user):
            return redirect("workflows:head_review", pk=req.pk)
        messages.info(request, "This request is not waiting for this review step.")
        return redirect("workflows:request_detail", pk=req.pk)

    review = _bm_review_ui()
    categories, categories_error = ([], None)
    selected_category_id = ""
    if review.get("show_arbor_category"):
        categories, categories_error = fetch_arbor_categories_for_ui()
        selected_category_id = default_arbor_category_id(req)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action not in review["action_set"]:
            messages.error(request, "That action is not available for this workflow step.")
            return redirect("workflows:bm_review", pk=req.pk)

        if action == "request_evidence":
            message = request.POST.get("evidence_request_message", "").strip()
            if not message:
                messages.error(
                    request,
                    "Please explain what evidence is needed.",
                )
            else:
                _apply_bm_capture(req, request.POST, review, categories)
                req.evidence_request_message = message
                req.evidence_requested_by = request.user
                req.evidence_requested_at = timezone.now()
                req.evidence_resume_status = "with_bm"
                req.status = "awaiting_evidence"
                req.save()
                messages.success(
                    request,
                    "Evidence requested — the staff member can upload it on their request.",
                )
                safe_notify(notify_planned_absence_evidence_requested, req, request.user)
                return redirect("workflows:my_tasks")
        elif action == "decline":
            _apply_bm_capture(req, request.POST, review, categories)
            req.reviewed_by_bm = request.user
            req.status = "declined"
            req.save()
            messages.success(request, "Request declined.")
            safe_notify(notify_planned_absence_declined, req, request.user, "bm_review")
            return redirect("workflows:my_tasks")
        elif action in {"forward", "escalate"}:
            _apply_bm_capture(req, request.POST, review, categories)
            if not _require_arbor_category(req, review):
                messages.error(
                    request,
                    "Please choose an Arbor absence category before forwarding.",
                )
                return redirect("workflows:bm_review", pk=req.pk)
            req.reviewed_by_bm = request.user
            req.status = "with_head"
            req.save()
            next_label = review.get("next_step_label") or "the next reviewer"
            if action == "escalate":
                messages.success(request, f"Escalated to {next_label}.")
            else:
                messages.success(request, f"Forwarded to {next_label}.")
            safe_notify(notify_planned_absence_forwarded, req, request.user)
            return redirect("workflows:my_tasks")

    return render(
        request,
        "workflows/bm_review.html",
        {
            "req": req,
            "review": review,
            "arbor_categories": categories,
            "arbor_categories_error": categories_error,
            "selected_category_id": selected_category_id,
            "answer_rows": _planned_absence_answer_rows(req),
        },
    )


@login_required
def head_review(request, pk):
    req = get_object_or_404(
        PlannedAbsenceRequest.objects.prefetch_related("attachments"),
        pk=pk,
    )
    if not _can_head_review(request.user):
        messages.error(request, "You do not have permission to approve this request.")
        return redirect("core:dashboard")
    if req.status != "with_head":
        messages.info(request, "This request is not waiting for Head approval.")
        return redirect("workflows:request_detail", pk=req.pk)

    review = _head_review_ui()
    # Head must pick/confirm the Arbor category used on write-back.
    show_category = True
    categories, categories_error = fetch_arbor_categories_for_ui()
    selected_category_id = default_arbor_category_id(req)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action not in review["action_set"]:
            messages.error(request, "That action is not available for this workflow step.")
            return redirect("workflows:head_review", pk=req.pk)

        _apply_arbor_category(req, request.POST, categories)
        if review["show_comments"]:
            req.head_comments = request.POST.get("head_comments", "").strip()
        req.reviewed_by_head = request.user

        if action == "request_evidence":
            message = request.POST.get("evidence_request_message", "").strip()
            if not message:
                messages.error(request, "Please explain what evidence is needed.")
            else:
                req.evidence_request_message = message
                req.evidence_requested_by = request.user
                req.evidence_requested_at = timezone.now()
                req.evidence_resume_status = "with_head"
                req.status = "awaiting_evidence"
                req.save()
                messages.success(
                    request,
                    "Evidence requested — the staff member can upload it on their request.",
                )
                safe_notify(notify_planned_absence_evidence_requested, req, request.user)
                return redirect("workflows:my_tasks")
        elif action == "approve":
            if not (req.arbor_category_id or "").strip():
                messages.error(
                    request,
                    "Please choose an Arbor absence category before approving.",
                )
                return redirect("workflows:head_review", pk=req.pk)

            overlaps, overlap_err = find_overlapping_arbor_absences(req)
            conflict_mode = (request.POST.get("arbor_conflict_mode") or "").strip()
            existing_id = (request.POST.get("arbor_existing_id") or "").strip()
            if overlaps and conflict_mode not in ARBOR_CONFLICT_MODES:
                req.save()
                messages.warning(
                    request,
                    "An overlapping absence already exists in Arbor. "
                    "Choose how to handle it before approving.",
                )
                return _render_head_review(
                    request,
                    req,
                    review,
                    categories,
                    categories_error,
                    selected_category_id=req.arbor_category_id or selected_category_id,
                    show_category=show_category,
                    overlaps=overlaps,
                    overlap_error=overlap_err,
                    require_conflict_choice=True,
                )
            if conflict_mode in {ARBOR_CONFLICT_OVERWRITE, ARBOR_CONFLICT_SKIP}:
                if not existing_id and overlaps:
                    existing_id = overlaps[0]["id"]
                if conflict_mode == ARBOR_CONFLICT_OVERWRITE and not existing_id:
                    messages.error(
                        request,
                        "Choose which existing Arbor absence to update.",
                    )
                    return redirect("workflows:head_review", pk=req.pk)
            else:
                conflict_mode = ARBOR_CONFLICT_ADD

            ok, result = write_planned_absence_to_arbor(
                req,
                conflict_mode=conflict_mode,
                existing_arbor_id=existing_id,
            )
            if ok:
                req.status = "synced"
                if result and result not in {"Written to Arbor", "skipped"}:
                    req.arbor_absence_id = result
                elif conflict_mode == ARBOR_CONFLICT_SKIP and existing_id:
                    req.arbor_absence_id = existing_id
                req.arbor_sync_error = ""
                req.save()
                if conflict_mode == ARBOR_CONFLICT_SKIP:
                    messages.success(
                        request,
                        "Approved in the portal — existing Arbor absence left unchanged.",
                    )
                elif conflict_mode == ARBOR_CONFLICT_OVERWRITE:
                    messages.success(
                        request,
                        "Approved and existing Arbor absence updated.",
                    )
                else:
                    messages.success(request, "Approved and written to Arbor.")
            else:
                req.status = "sync_failed"
                req.arbor_sync_error = result
                req.save()
                messages.error(
                    request,
                    f"Approved locally, but Arbor write failed: {result}",
                )
            safe_notify(notify_planned_absence_approved, req, request.user)
            return redirect("workflows:my_tasks")
        elif action == "decline":
            req.status = "declined"
            req.save()
            messages.info(request, "Request declined.")
            safe_notify(notify_planned_absence_declined, req, request.user, "head_approval")
            return redirect("workflows:my_tasks")

    overlaps, overlap_err = find_overlapping_arbor_absences(req)
    return _render_head_review(
        request,
        req,
        review,
        categories,
        categories_error,
        selected_category_id=selected_category_id,
        show_category=show_category,
        overlaps=overlaps,
        overlap_error=overlap_err,
    )


def _render_head_review(
    request,
    req,
    review,
    categories,
    categories_error,
    *,
    selected_category_id,
    show_category,
    overlaps=None,
    overlap_error=None,
    require_conflict_choice=False,
):
    return render(
        request,
        "workflows/head_review.html",
        {
            "req": req,
            "review": review,
            "arbor_categories": categories,
            "arbor_categories_error": categories_error,
            "selected_category_id": selected_category_id,
            "show_arbor_category": show_category,
            "answer_rows": _planned_absence_answer_rows(req),
            "arbor_overlaps": overlaps or [],
            "arbor_overlap_error": overlap_error or "",
            "require_conflict_choice": require_conflict_choice,
            "default_overlap_id": (overlaps[0]["id"] if overlaps else ""),
        },
    )



@login_required
def rtw_complete(request, pk):
    record = get_object_or_404(
        ReturnToWorkRecord.objects.select_related("absence_snapshot", "staff_user"),
        pk=pk,
    )
    is_owner = record.staff_user_id == request.user.id
    if not is_owner and not can_manage_rtw(request.user):
        messages.error(request, "You do not have permission to complete this form.")
        return redirect("core:dashboard")

    if record.status != "pending_staff":
        if (
            record.status == "pending_review"
            and _can_rtw_review(request.user)
            and not _rtw_is_subject(request.user, record)
        ):
            return redirect("workflows:rtw_review", pk=record.pk)
        messages.info(request, "This return-to-work form is no longer waiting for you.")
        return redirect("core:dashboard")

    if not record.absence_has_ended():
        messages.info(
            request,
            "This absence has not ended yet in Arbor, so the return-to-work form "
            "is not due.",
        )
        return redirect("core:dashboard")

    form_def = FormDefinition.get_active("rtw")
    if not form_def:
        messages.error(request, "The return-to-work form has not been set up yet.")
        return redirect("core:dashboard")

    staff_roles = staff_filled_by_values("rtw")
    if request.method == "POST":
        extra_form, form_blocks = build_bound_form(
            form_def.schema, filled_by=staff_roles, data=request.POST
        )
        if extra_form.is_valid():
            submission = FormSubmission.objects.create(
                form_definition=form_def,
                answers=extra_form.cleaned_data,
                submitted_by=request.user,
            )
            record.form_submission = submission
            record.status = "pending_review"
            if not record.staff_user_id:
                record.staff_user = request.user
            record.save()
            messages.success(
                request,
                "Thanks — your return-to-work form has been sent for review.",
            )
            safe_notify(notify_rtw_submitted, record)
            return redirect("core:dashboard")
    else:
        extra_form, form_blocks = build_bound_form(
            form_def.schema, filled_by=staff_roles
        )

    return render(
        request,
        "workflows/rtw_complete.html",
        {
            "record": record,
            "extra_form": extra_form,
            "form_blocks": form_blocks,
        },
    )


@login_required
@require_POST
def rtw_remind(request, pk):
    record = get_object_or_404(
        ReturnToWorkRecord.objects.select_related("staff_user", "absence_snapshot"),
        pk=pk,
    )
    if not can_manage_rtw(request.user):
        messages.error(request, "You do not have permission to send RTW reminders.")
        return redirect("core:dashboard")
    if record.status != "pending_staff":
        messages.info(request, "This return-to-work form is no longer waiting on staff.")
        return _redirect_awaiting_rtw(request)

    if not record.absence_has_ended():
        messages.info(
            request,
            "This absence end date is still in the future in Arbor — "
            "a reminder is not due yet.",
        )
        return _redirect_awaiting_rtw(request)

    if not record.staff_user_id:
        messages.error(
            request,
            "This record is not linked to a portal user, so no reminder can be sent.",
        )
        return _redirect_awaiting_rtw(request)

    if not user_email(record.staff_user):
        messages.error(
            request,
            f"{_rtw_staff_name(record)} has no email address on their portal account.",
        )
        return _redirect_awaiting_rtw(request)

    ok, detail = safe_notify(notify_rtw_reminder, record, request.user)
    if ok:
        _mark_rtw_reminded(record)
        messages.success(
            request,
            f"Reminder sent to {_rtw_staff_name(record)}"
            f" ({user_email(record.staff_user)}).",
        )
    else:
        messages.error(
            request,
            f"Could not send reminder to {_rtw_staff_name(record)}: {detail}",
        )
    return _redirect_awaiting_rtw(request)


def _mark_rtw_reminded(record):
    """Record a successful chase-up email against this RTW."""
    record.last_reminded_at = timezone.now()
    record.reminder_count = (record.reminder_count or 0) + 1
    record.save(update_fields=["last_reminded_at", "reminder_count", "updated_at"])


def _dismiss_pending_rtws(user, records, reason):
    """Mark pending staff RTWs as dismissed with a shared reason."""
    now = timezone.now()
    reason = reason[:2000]
    count = 0
    for record in records:
        if record.status != "pending_staff":
            continue
        record.status = "dismissed"
        record.dismiss_reason = reason
        record.dismissed_by = user
        record.dismissed_at = now
        record.save(
            update_fields=[
                "status",
                "dismiss_reason",
                "dismissed_by",
                "dismissed_at",
                "updated_at",
            ]
        )
        count += 1
    return count


def _redirect_awaiting_rtw(request=None):
    period = ""
    if request is not None:
        period = (request.POST.get("rtw_period") or request.GET.get("rtw_period") or "").strip()
    if period not in {"all", "this_week", "last_week", "this_month", "last_month"}:
        period = ""
    url = reverse("core:dashboard")
    if period and period != "all":
        url += "?rtw_period=" + period
    return redirect(url + "#awaiting-rtw")


@login_required
@require_POST
def rtw_dismiss(request, pk):
    """Take a pending staff RTW off the chase list and keep the reason."""
    record = get_object_or_404(
        ReturnToWorkRecord.objects.select_related("absence_snapshot"),
        pk=pk,
    )
    if not can_manage_rtw(request.user):
        messages.error(request, "You do not have permission to dismiss return-to-work records.")
        return redirect("core:dashboard")
    if record.status != "pending_staff":
        messages.info(request, "This return-to-work record is no longer waiting on staff.")
        return _redirect_awaiting_rtw(request)

    reason = (request.POST.get("reason") or "").strip()
    if not reason:
        messages.error(request, "Enter a short reason to dismiss this return-to-work.")
        return _redirect_awaiting_rtw(request)

    _dismiss_pending_rtws(request.user, [record], reason)
    messages.success(
        request,
        f"Dismissed the return-to-work for {_rtw_staff_name(record)}.",
    )
    return _redirect_awaiting_rtw(request)


def _selected_rtw_ids(request):
    only_id = (request.POST.get("only_id") or "").strip()
    raw_ids = [only_id] if only_id else request.POST.getlist("ids")
    ids = []
    for raw in raw_ids:
        if str(raw).isdigit():
            ids.append(int(raw))
    return ids


@login_required
@require_POST
def rtw_bulk(request):
    """Remind or dismiss the ticked awaiting-staff RTWs."""
    if not can_manage_rtw(request.user):
        messages.error(request, "You do not have permission to update these return-to-work records.")
        return redirect("core:dashboard")

    action = (request.POST.get("bulk_action") or "dismiss").strip()
    ids = _selected_rtw_ids(request)
    if not ids:
        messages.error(request, "Tick at least one return-to-work first.")
        return _redirect_awaiting_rtw(request)

    records = list(
        ReturnToWorkRecord.objects.filter(pk__in=ids, status="pending_staff").select_related(
            "absence_snapshot", "staff_user"
        )
    )
    if action == "remind":
        sent = skipped = 0
        for record in records:
            if (
                record.absence_has_ended()
                and record.staff_user_id
                and user_email(record.staff_user)
            ):
                ok, _detail = safe_notify(notify_rtw_reminder, record, request.user)
                if ok:
                    _mark_rtw_reminded(record)
                    sent += 1
                else:
                    skipped += 1
            else:
                skipped += 1
        if sent and skipped:
            messages.success(
                request,
                f"Reminders sent for {sent}. {skipped} skipped (no email, or not yet due).",
            )
        elif sent:
            messages.success(
                request,
                f"Reminder sent for {sent} return-to-work form{'' if sent == 1 else 's'}.",
            )
        else:
            messages.error(
                request,
                "No reminders sent. Those records need a linked staff email.",
            )
        return _redirect_awaiting_rtw(request)

    reason = (request.POST.get("reason") or "").strip()
    if not reason:
        messages.error(request, "Enter a short reason to dismiss these return-to-work forms.")
        return _redirect_awaiting_rtw(request)
    count = _dismiss_pending_rtws(request.user, records, reason)
    if count == 1 and records:
        messages.success(
            request,
            f"Dismissed the return-to-work for {_rtw_staff_name(records[0])}.",
        )
    elif count:
        messages.success(request, f"Dismissed {count} return-to-work forms.")
    else:
        messages.info(request, "Those return-to-work forms were already dealt with.")
    return _redirect_awaiting_rtw(request)


@login_required
@require_POST
def rtw_dismiss_selected(request):
    """Dismiss one or many pending staff RTWs with the same reason."""
    request.POST = request.POST.copy()
    request.POST.setdefault("bulk_action", "dismiss")
    return rtw_bulk(request)


@login_required
def rtw_review(request, pk):
    record = get_object_or_404(
        ReturnToWorkRecord.objects.select_related(
            "absence_snapshot",
            "staff_user",
            "form_submission",
            "form_submission__form_definition",
        ),
        pk=pk,
    )

    if record.status == "pending_staff":
        if record.staff_user_id == request.user.id or can_manage_rtw(request.user):
            return redirect("workflows:rtw_complete", pk=record.pk)
        messages.info(request, "This record is still waiting for the staff form.")
        return redirect("workflows:my_tasks")

    if record.status == "pending_review":
        if not _can_rtw_review(request.user):
            messages.error(request, "You do not have permission to review this record.")
            return redirect("core:dashboard")
        review = _rtw_review_ui()
        step_key = "rtw_review"
    elif record.status == "escalated":
        if not _can_rtw_bm(request.user):
            messages.error(request, "You do not have permission to review this record.")
            return redirect("core:dashboard")
        review = _rtw_bm_ui()
        step_key = "bm_meeting"
    else:
        messages.info(request, "This return-to-work record is already closed.")
        return redirect("workflows:my_tasks")

    self_conflict = _rtw_self_review_conflict(request.user, record)
    if self_conflict and request.method == "POST":
        messages.error(
            request,
            "You cannot review your own return-to-work. "
            "Please ask the backup reviewer (or another colleague) to action it.",
        )
        return redirect("workflows:rtw_review", pk=record.pk)

    form_def = FormDefinition.get_active("rtw")
    schema = _rtw_form_schema(record) or ((form_def.schema if form_def else []) or [])
    step_roles = step_filled_by_values("rtw", step_key)
    existing_answers = (
        record.form_submission.answers if record.form_submission_id else {}
    ) or {}

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action not in review["action_set"]:
            messages.error(request, "That action is not available for this workflow step.")
            return redirect("workflows:rtw_review", pk=record.pk)

        step_form, form_blocks = build_bound_form(
            schema,
            filled_by=step_roles,
            data=request.POST,
            answers=existing_answers,
        )
        if form_blocks and not step_form.is_valid():
            messages.error(request, "Please complete the required questions for this step.")
        else:
            if form_blocks and step_form.is_valid():
                _merge_rtw_answers(record, step_form.cleaned_data, form_def)
                record.refresh_from_db()

            if review["show_comments"]:
                record.reviewer_notes = request.POST.get("reviewer_notes", "").strip()
            record.reviewed_by = request.user
            record.reviewed_at = timezone.now()

            if action == "close":
                record.status = "closed"
                record.save()
                messages.success(request, "Return to work record closed.")
                safe_notify(notify_rtw_closed, record, request.user)
                return redirect("workflows:my_tasks")

            if action == "further_action" and step_key == "bm_meeting":
                record.status = "further_action"
                record.save()
                messages.success(
                    request,
                    "Flagged as further action required. "
                    "You can develop the follow-up steps later.",
                )
                return redirect("workflows:my_tasks")

            if action == "escalate" and step_key == "rtw_review":
                record.escalation_reason = request.POST.get(
                    "escalation_reason", ""
                ).strip()
                record.status = "escalated"
                if not record.escalated_at:
                    record.escalated_at = timezone.now()
                record.save()
                next_label = review.get("next_step_label") or "the next reviewer"
                messages.success(request, f"Referred to {next_label}.")
                safe_notify(notify_rtw_escalated, record, request.user)
                return redirect("workflows:my_tasks")

            messages.error(request, "That action is not available for this workflow step.")
            return redirect("workflows:rtw_review", pk=record.pk)

        # Re-bind invalid step form for re-display below
        extra_form, form_blocks = step_form, form_blocks
    else:
        extra_form, form_blocks = build_bound_form(
            schema,
            filled_by=step_roles,
            answers=existing_answers,
        )

    return render(
        request,
        "workflows/rtw_review.html",
        {
            "record": record,
            "review": review,
            "answer_rows": _rtw_answer_rows(record),
            "answer_sections": _rtw_answer_sections(record),
            "staff_name": _rtw_staff_name(record),
            "extra_form": extra_form,
            "form_blocks": form_blocks,
            "step_key": step_key,
            "absence_ctx": absence_context_for_rtw(record),
            "self_conflict": self_conflict,
        },
    )
