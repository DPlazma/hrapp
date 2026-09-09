from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.models import WorkflowRoleConfig
from workflows.arbor_writeback import (
    parse_form_datetime,
    portal_absence_types,
    write_planned_absence_to_arbor,
)
from workflows.attachments import save_uploaded_files
from workflows.form_renderer import build_bound_form, build_form_from_schema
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
    notify_rtw_escalated,
    safe_notify,
)
from workflows.workflow_schema import get_review_config, user_can_act_on


def _user_has_role(user, role_key):
    try:
        cfg = WorkflowRoleConfig.objects.get(role_key=role_key)
    except WorkflowRoleConfig.DoesNotExist:
        return False
    return user in (cfg.assigned_user, cfg.backup_user)


def _can_bm_review(user):
    return (
        user_can_act_on(user, "planned_absence", "bm_review")
        or _user_has_role(user, "business_manager")
        or _user_has_role(user, "deputy_head")
        or user.is_staff
    )


def _can_head_review(user):
    return (
        user_can_act_on(user, "planned_absence", "head_approval")
        or _user_has_role(user, "head_teacher")
        or user.is_staff
    )


def _can_rtw_review(user):
    return (
        user_can_act_on(user, "rtw", "rtw_review")
        or _user_has_role(user, "rtw_reviewer")
        or user.is_staff
    )


def _can_view_request(user, req):
    if req.requester_id == user.id or user.is_staff:
        return True
    return _can_bm_review(user) or _can_head_review(user)


def _absence_types():
    return portal_absence_types()


def _apply_bm_capture(req, post, review):
    if review["show_payment_type"]:
        req.payment_type = post.get("payment_type", "")
    if review["show_cover_required"]:
        req.cover_required = post.get("cover_required") == "on"
    if review["show_comments"]:
        req.bm_comments = post.get("bm_comments", "").strip()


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


@login_required
def request_time_off(request):
    form_def = FormDefinition.get_active("planned_absence")
    extra_form = None
    form_blocks = []

    if form_def:
        if request.method == "POST":
            extra_form, form_blocks = build_bound_form(
                form_def.schema, filled_by="staff", data=request.POST
            )
        else:
            extra_form, form_blocks = build_bound_form(
                form_def.schema, filled_by="staff"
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
    """Single inbox for every review step this user can act on."""
    tasks = []

    if _can_bm_review(request.user):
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

    if _can_head_review(request.user):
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

    if _can_rtw_review(request.user):
        rtw_step = _rtw_review_ui()
        for record in ReturnToWorkRecord.objects.filter(
            status__in=["pending_review", "escalated"]
        ).select_related("absence_snapshot", "staff_user"):
            name = (
                record.absence_snapshot.staff_name
                if record.absence_snapshot_id
                else (record.staff_user.get_full_name() if record.staff_user_id else "Staff")
            )
            tasks.append(
                {
                    "kind": "rtw",
                    "step_label": rtw_step["step_label"],
                    "who": name,
                    "summary": record.absence_snapshot.category if record.absence_snapshot_id else "Return to work",
                    "badge": record.get_status_display(),
                    "badge_class": "text-bg-secondary",
                    "url_name": "workflows:rtw_review",
                    "pk": record.pk,
                    "attachment_count": 0,
                    "sort_at": record.updated_at or record.created_at,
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
                _apply_bm_capture(req, request.POST, review)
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
            _apply_bm_capture(req, request.POST, review)
            req.reviewed_by_bm = request.user
            req.status = "declined"
            req.save()
            messages.success(request, "Request declined.")
            safe_notify(notify_planned_absence_declined, req, request.user, "bm_review")
            return redirect("workflows:my_tasks")
        elif action in {"forward", "escalate"}:
            _apply_bm_capture(req, request.POST, review)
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
        {"req": req, "review": review},
    )


@login_required
def head_review_list(request):
    if not _can_head_review(request.user):
        messages.error(request, "You do not have permission to view this page.")
        return redirect("core:dashboard")

    requests_qs = PlannedAbsenceRequest.objects.filter(status="with_head").select_related(
        "requester", "reviewed_by_bm"
    ).prefetch_related("attachments")
    awaiting = PlannedAbsenceRequest.objects.filter(
        status="awaiting_evidence",
        evidence_resume_status="with_head",
    ).select_related("requester")
    return render(
        request,
        "workflows/head_review_list.html",
        {"requests": requests_qs, "awaiting": awaiting},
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

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action not in review["action_set"]:
            messages.error(request, "That action is not available for this workflow step.")
            return redirect("workflows:head_review", pk=req.pk)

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
            ok, result = write_planned_absence_to_arbor(req)
            if ok:
                req.status = "synced"
                if result and result != "Written to Arbor":
                    req.arbor_absence_id = result
                req.arbor_sync_error = ""
                req.save()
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

    return render(
        request,
        "workflows/head_review.html",
        {"req": req, "review": review},
    )


@login_required
def rtw_review_list(request):
    if not _can_rtw_review(request.user):
        messages.error(request, "You do not have permission to view this page.")
        return redirect("core:dashboard")

    records = ReturnToWorkRecord.objects.filter(
        status__in=["pending_review", "escalated"]
    ).select_related("absence_snapshot", "staff_user")
    return render(request, "workflows/rtw_review_list.html", {"records": records})


@login_required
def rtw_review(request, pk):
    record = get_object_or_404(ReturnToWorkRecord, pk=pk)
    if not _can_rtw_review(request.user):
        messages.error(request, "You do not have permission to review this record.")
        return redirect("core:dashboard")

    review = _rtw_review_ui()
    form_def = FormDefinition.get_active("rtw")
    reviewer_form = None
    if form_def:
        answers = record.form_submission.answers if record.form_submission else {}
        reviewer_form = build_form_from_schema(
            form_def.schema,
            answers=answers,
            filled_by="reviewer",
        )

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action not in review["action_set"]:
            messages.error(request, "That action is not available for this workflow step.")
            return redirect("workflows:rtw_review", pk=record.pk)

        if review["show_comments"]:
            record.reviewer_notes = request.POST.get("reviewer_notes", "").strip()
        record.reviewed_by = request.user
        record.reviewed_at = timezone.now()
        if action == "close":
            record.status = "closed"
            messages.success(request, "Return to work record closed.")
            record.save()
        elif action == "escalate":
            record.escalation_reason = request.POST.get("escalation_reason", "").strip()
            record.status = "escalated"
            next_label = review.get("next_step_label") or "the next reviewer"
            messages.success(request, f"Referred to {next_label}.")
            record.save()
            safe_notify(notify_rtw_escalated, record, request.user)
            return redirect("workflows:my_tasks")

        return redirect("workflows:my_tasks")

    ctx = {"record": record, "review": review}
    if reviewer_form:
        ctx["reviewer_form"] = reviewer_form()
    return render(request, "workflows/rtw_review.html", ctx)
