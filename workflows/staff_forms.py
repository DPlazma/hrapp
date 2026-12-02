"""Staff forms: tagged FormDefinitions that logged-in staff can open and submit."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse

from workflows.form_renderer import build_bound_form
from workflows.form_schema import staff_filled_by_values
from workflows.models import FormDefinition, FormSubmission

# System forms with their own dedicated fill UIs.
SPECIAL_FILL_URLS = {
    "planned_absence": "workflows:request_time_off",
}

# Triggered by Arbor / review — not free-standing fill links.
BLOCKED_FREE_FILL_KEYS = frozenset({"rtw"})


def _staff_filled_by(form_def):
    key = form_def.key or form_def.workflow_type
    return staff_filled_by_values(key) if key in {"planned_absence", "rtw"} else "staff"


@login_required
def staff_forms_list(request):
    forms = list(FormDefinition.active_staff_forms())
    return render(
        request,
        "workflows/staff_forms_list.html",
        {"forms": forms},
    )


@login_required
def staff_form_fill(request, key):
    form_def = FormDefinition.get_active_by_key(key)
    if not form_def or not form_def.appears_on_staff_forms:
        messages.error(request, "That form is not available.")
        return redirect("staff_forms:list")

    if key in SPECIAL_FILL_URLS:
        return redirect(SPECIAL_FILL_URLS[key])

    if key in BLOCKED_FREE_FILL_KEYS:
        messages.info(
            request,
            "Return-to-work forms are opened from your tasks when a sickness ends.",
        )
        return redirect("workflows:my_tasks")

    filled_by = _staff_filled_by(form_def)
    extra_form = None
    form_blocks = []

    if request.method == "POST":
        extra_form, form_blocks = build_bound_form(
            form_def.schema or [], filled_by=filled_by, data=request.POST
        )
        if extra_form.is_valid():
            FormSubmission.objects.create(
                form_definition=form_def,
                answers=extra_form.cleaned_data,
                submitted_by=request.user,
            )
            messages.success(request, f"Submitted “{form_def.display_name}”. Thank you.")
            return redirect("staff_forms:list")
        messages.error(request, "Please complete all required fields.")
    else:
        extra_form, form_blocks = build_bound_form(
            form_def.schema or [], filled_by=filled_by
        )

    share_url = request.build_absolute_uri(
        reverse("staff_forms:fill", kwargs={"key": form_def.key})
    )
    return render(
        request,
        "workflows/staff_form_fill.html",
        {
            "form_def": form_def,
            "extra_form": extra_form,
            "form_blocks": form_blocks,
            "share_url": share_url,
            "is_admin": request.user.is_staff,
        },
    )
