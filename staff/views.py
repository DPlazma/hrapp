from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from staff.access import (
    can_manage_probation,
    can_open_staff_profile,
    can_view_staff_profiles,
)
from staff.models import StaffProfile
from staff.reports import (
    further_action_rtws,
    school_rtw_workload,
    school_sickness_summary,
    staff_sickness_report,
)
from workflows.absence_stats import format_days_label, sickness_stats_for_staff
from workflows.models import PlannedAbsenceRequest, ReturnToWorkRecord
from workflows.views import _rtw_answer_rows, _rtw_answer_sections, _rtw_staff_name


User = get_user_model()


def _hr_required(view_func):
    @login_required
    def wrapper(request, *args, **kwargs):
        if not can_view_staff_profiles(request.user):
            messages.error(request, "You do not have permission to view staff records.")
            return redirect("core:dashboard")
        return view_func(request, *args, **kwargs)

    return wrapper


def _staff_name_search_q(q: str) -> Q:
    """Match staff when the query is a full name, surname, email, username, or Arbor ID.

    Multi-word queries (e.g. "Jane Smith") require every token to appear in
    first name, last name, email, or username — so forename+surname works.
    """
    q = (q or "").strip()
    if not q:
        return Q()

    tokens = [t for t in q.replace(",", " ").split() if t]
    query = Q()
    for token in tokens:
        query &= (
            Q(user__first_name__icontains=token)
            | Q(user__last_name__icontains=token)
            | Q(user__email__icontains=token)
            | Q(user__username__icontains=token)
        )
    if q.isdigit():
        query |= Q(arbor_staff_id=int(q))
    return query


@_hr_required
def staff_list(request):
    q = (request.GET.get("q") or "").strip()
    profiles = StaffProfile.objects.select_related("user").filter(user__is_active=True)
    if q:
        profiles = profiles.filter(_staff_name_search_q(q))
    profiles = profiles.order_by("user__last_name", "user__first_name")[:200]
    return render(
        request,
        "staff/staff_list.html",
        {"profiles": profiles, "q": q},
    )


@_hr_required
def reports_dashboard(request):
    """HR glance dashboard + entry point for per-staff sickness reports."""
    q = (request.GET.get("q") or "").strip()
    search_profiles = []
    if q:
        search_profiles = list(
            StaffProfile.objects.select_related("user")
            .filter(user__is_active=True)
            .filter(_staff_name_search_q(q))
            .order_by("user__last_name", "user__first_name")[:25]
        )

    workload = school_rtw_workload()
    sickness = school_sickness_summary(months=12, top_n=10)
    further = further_action_rtws(limit=15)

    return render(
        request,
        "staff/reports_dashboard.html",
        {
            "q": q,
            "search_profiles": search_profiles,
            "workload": workload,
            "sickness": sickness,
            "further_action_rows": further,
        },
    )


@_hr_required
def staff_report(request, user_id):
    """Printable sickness / RTW report for one staff member."""
    profile = get_object_or_404(
        StaffProfile.objects.select_related("user"),
        user_id=user_id,
    )
    report = staff_sickness_report(profile.user, months=12)
    return render(
        request,
        "staff/staff_report.html",
        {
            "profile": profile,
            "staff_user": profile.user,
            "report": report,
            "auto_print": request.GET.get("print") == "1",
        },
    )


@login_required
def staff_profile(request, user_id):
    profile = get_object_or_404(
        StaffProfile.objects.select_related(
            "user", "line_manager", "pathway_lead"
        ),
        user_id=user_id,
    )
    user = profile.user
    is_owner = user.id == request.user.id
    if not is_owner and not can_open_staff_profile(request.user):
        messages.error(request, "You do not have permission to view staff records.")
        return redirect("core:dashboard")

    if request.method == "POST" and request.POST.get("action") == "save_probation":
        if not can_manage_probation(request.user):
            messages.error(request, "You do not have permission to edit probation details.")
            return redirect("core:dashboard")
        from datetime import date as date_cls

        start_raw = (request.POST.get("probation_start_date") or "").strip()
        track = (request.POST.get("probation_track") or "6_6").strip()
        manager_id = (request.POST.get("line_manager_id") or "").strip()
        lead_id = (request.POST.get("pathway_lead_id") or "").strip()
        try:
            profile.probation_start_date = (
                date_cls.fromisoformat(start_raw) if start_raw else None
            )
        except ValueError:
            messages.error(request, "Invalid probation start date.")
            return redirect("staff:staff_profile", user_id=user_id)
        if track in {c[0] for c in StaffProfile.TRACK_CHOICES}:
            profile.probation_track = track
        profile.line_manager_id = int(manager_id) if manager_id.isdigit() else None
        profile.pathway_lead_id = int(lead_id) if lead_id.isdigit() else None
        profile.save()
        messages.success(request, "Probation details saved.")
        return redirect(f"{request.path}?tab=probation")

    rtw_records = list(
        ReturnToWorkRecord.objects.filter(staff_user=user)
        .select_related(
            "absence_snapshot", "form_submission", "reviewed_by", "dismissed_by"
        )
        .order_by("-created_at")[:100]
    )
    absences = list(
        PlannedAbsenceRequest.objects.filter(requester=user)
        .select_related("reviewed_by_bm", "reviewed_by_head")
        .order_by("-created_at")[:100]
    )
    from workflows.models import WorkflowCase

    cases = list(
        WorkflowCase.objects.filter(subject_user=user)
        .order_by("-created_at")[:20]
    )
    open_probation_case = next(
        (
            c
            for c in cases
            if c.workflow_key == "probation" and c.status == WorkflowCase.STATUS_OPEN
        ),
        None,
    )
    staff_users = (
        User.objects.filter(is_active=True)
        .order_by("last_name", "first_name", "username")
    )

    allowed_tabs = {"overview", "rtw", "absences", "probation"}
    active_tab = (request.GET.get("tab") or "").strip().lower()
    if active_tab not in allowed_tabs:
        if open_probation_case:
            active_tab = "probation"
        elif any(r.status == "pending_staff" for r in rtw_records):
            active_tab = "rtw"
        else:
            active_tab = "overview"

    sickness_stats = sickness_stats_for_staff(staff_user=user, months=12)

    return render(
        request,
        "staff/staff_profile.html",
        {
            "profile": profile,
            "staff_user": user,
            "rtw_records": rtw_records,
            "absences": absences,
            "cases": cases,
            "open_probation_case": open_probation_case,
            "staff_users": staff_users,
            "track_choices": StaffProfile.TRACK_CHOICES,
            "can_manage_probation": can_manage_probation(request.user),
            "active_tab": active_tab,
            "sickness_stats": sickness_stats,
            "sickness_days_label": format_days_label(sickness_stats["working_days"]),
            "sickness_previous_days_label": format_days_label(
                sickness_stats["previous_working_days"]
            ),
        },
    )


@login_required
def rtw_print(request, pk):
    record = get_object_or_404(
        ReturnToWorkRecord.objects.select_related(
            "absence_snapshot",
            "staff_user",
            "form_submission",
            "form_submission__form_definition",
            "reviewed_by",
        ),
        pk=pk,
    )
    is_owner = record.staff_user_id == request.user.id
    if not is_owner and not can_open_staff_profile(request.user):
        messages.error(request, "You do not have permission to view this record.")
        return redirect("core:dashboard")

    return render(
        request,
        "staff/rtw_print.html",
        {
            "record": record,
            "staff_name": _rtw_staff_name(record),
            "answer_rows": _rtw_answer_rows(record),
            "answer_sections": _rtw_answer_sections(record),
            "auto_print": request.GET.get("print") == "1",
        },
    )
