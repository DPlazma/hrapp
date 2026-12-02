import json
import uuid
from datetime import datetime
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files.storage import default_storage
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from policies.access import (
    can_author_policies,
    can_use_policies,
    policy_author_candidates,
)
from policies.assignments import (
    acknowledgement_for,
    active_staff_users,
    assignment_stats,
    assignments_for_user,
    sync_policy_assignments,
    user_can_read_policy,
)
from policies.notifications import (
    notify_policy_ack_reminder,
    notify_policy_review_due,
    safe_notify,
)
from policies.reminders import (
    DEFAULT_REVIEW_LEAD_DAYS,
    outstanding_assignments,
    policies_review_status,
)
from workflows.notifications import user_email
from policies.models import (
    DEFAULT_RESPONSIBILITY_TEXT,
    DOCUMENT_STATUS_CHOICES,
    REVIEW_FREQUENCY_CHOICES,
    SECTION_TYPES,
    WEBSITE_CHOICES,
    Policy,
    PolicyAcknowledgement,
    PolicyAssignment,
    PolicyTemplate,
    compute_next_review_date,
    normalize_body_block,
)
from policies.preview import policy_preview_context, template_preview_context
from policies.docx_import import import_docx_to_blocks
from policies.quiz import quiz_requires_pass, score_quiz
from workflows.form_renderer import build_bound_form
from workflows.models import FormDefinition, FormSubmission


def _parse_date(value):
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_history_entries(request):
    """Build history_entries from parallel POST lists."""
    versions = request.POST.getlist("history_version")
    dates = request.POST.getlist("history_date")
    summaries = request.POST.getlist("history_summary")
    entries = []
    for i, version in enumerate(versions):
        version = (version or "").strip()
        if not version:
            continue
        date = (dates[i] if i < len(dates) else "") or ""
        summary = (summaries[i] if i < len(summaries) else "") or ""
        entries.append(
            {
                "version": version[:20],
                "date": date.strip()[:40],
                "summary": summary.strip()[:500],
            }
        )
    return entries


def _active_policy_quizzes():
    return list(
        FormDefinition.objects.filter(
            is_active=True,
            purpose__in=[
                FormDefinition.PURPOSE_POLICY,
                FormDefinition.PURPOSE_BOTH,
            ],
        ).order_by("name", "-version")
    )


def _author_display_name(user):
    return (user.get_full_name() or user.username or "").strip()


def _author_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not can_author_policies(request.user):
            messages.error(request, "You do not have permission to manage policies.")
            return redirect("policies:home")
        return view_func(request, *args, **kwargs)

    return wrapper


def _redirect_template_edit(template):
    if template and template.pk:
        return redirect("policies:template_edit", pk=template.pk)
    return redirect("policies:template_new")


def _parse_body_blocks(raw):
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return None, "Body blocks data was invalid."
    if not isinstance(data, list):
        return None, "Body blocks data was invalid."
    cleaned = []
    seen = set()
    for index, item in enumerate(data, start=1):
        block = normalize_body_block(item)
        if not block:
            return None, f"Body block {index} needs a heading."
        if block["id"] in seen:
            block["id"] = uuid.uuid4().hex[:12]
        seen.add(block["id"])
        cleaned.append(block)
    return cleaned, None


def _save_block_images(request, blocks, policy_id):
    """Attach uploaded files named block_image_<blockId>_<itemId> onto gallery items."""
    for block in blocks:
        if block.get("type") != "image":
            continue
        items = block.get("images") or []
        for item in items:
            item_id = item.get("id") or ""
            if not item_id:
                continue
            key = f"block_image_{block['id']}_{item_id}"
            uploaded = request.FILES.get(key)
            if not uploaded:
                continue
            ext = Path(uploaded.name).suffix.lower() or ".png"
            if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                ext = ".png"
            path = f"policies/body/{policy_id}/{block['id']}_{item_id}{ext}"
            if default_storage.exists(path):
                default_storage.delete(path)
            saved = default_storage.save(path, uploaded)
            item["image"] = saved
        # Also accept legacy single-file upload name for older drafts mid-edit
        legacy_key = f"block_image_{block['id']}"
        legacy = request.FILES.get(legacy_key)
        if legacy and items:
            ext = Path(legacy.name).suffix.lower() or ".png"
            if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                ext = ".png"
            item = items[0]
            path = f"policies/body/{policy_id}/{block['id']}_{item['id']}{ext}"
            if default_storage.exists(path):
                default_storage.delete(path)
            item["image"] = default_storage.save(path, legacy)
    return blocks


def _delete_policy_media(policy):
    """Best-effort cleanup of uploaded body images for a policy."""
    for block in policy.body_blocks or []:
        if not isinstance(block, dict) or block.get("type") != "image":
            continue
        paths = []
        if block.get("image"):
            paths.append(block["image"])
        for item in block.get("images") or []:
            if isinstance(item, dict) and item.get("image"):
                paths.append(item["image"])
        for path in paths:
            try:
                if default_storage.exists(path):
                    default_storage.delete(path)
            except Exception:
                pass


def _author_nav(active):
    return {"nav_active": active}


@login_required
def home(request):
    if not can_use_policies(request.user):
        messages.error(request, "You do not have access to policies.")
        return redirect("core:dashboard")

    is_author = can_author_policies(request.user)
    outstanding, completed = assignments_for_user(request.user)
    ctx = {
        "is_author": is_author,
        "outstanding": outstanding,
        "completed": completed,
        "template_count": (
            PolicyTemplate.objects.filter(is_active=True).count() if is_author else 0
        ),
        "policy_count": Policy.objects.count() if is_author else 0,
        **_author_nav("mine"),
    }
    return render(request, "policies/home.html", ctx)


@login_required
@_author_required
def library(request):
    scope = (request.GET.get("scope") or "").strip().lower()
    if scope in {"mine", "all"}:
        request.session["policy_library_scope"] = scope
    else:
        scope = request.session.get("policy_library_scope", "mine")
        if scope not in {"mine", "all"}:
            scope = "mine"

    policies = Policy.objects.select_related("template", "updated_by").prefetch_related(
        "owners"
    )
    if scope == "mine":
        policies = policies.filter(owners=request.user).distinct()
    policies = list(policies)
    for policy in policies:
        policy.assignment_stats = assignment_stats(policy)
        policy.owner_names = [
            u.get_full_name() or u.username for u in policy.owners.all()
        ]
    return render(
        request,
        "policies/library.html",
        {
            "policies": policies,
            "templates": PolicyTemplate.objects.filter(is_active=True),
            "library_scope": scope,
            **_author_nav("library"),
        },
    )


@login_required
@_author_required
def policy_new(request):
    templates = PolicyTemplate.objects.filter(is_active=True)
    if not templates.exists():
        messages.info(request, "Create a template first, then start a policy.")
        return redirect("policies:template_list")

    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        template_id = request.POST.get("template_id")
        template = PolicyTemplate.objects.filter(pk=template_id, is_active=True).first()
        if not title:
            messages.error(request, "Enter a policy title.")
            return redirect("policies:policy_new")
        if not template:
            messages.error(request, "Choose a template.")
            return redirect("policies:policy_new")

        policy = Policy.objects.create(
            template=template,
            title=title,
            subtitle=(request.POST.get("subtitle") or "").strip(),
            reviewer=_author_display_name(request.user),
            created_by=request.user,
            updated_by=request.user,
            body_blocks=[],
            history_entries=[
                {
                    "version": "1.0",
                    "date": "",
                    "summary": "Draft created",
                }
            ],
        )
        policy.owners.add(request.user)
        messages.success(request, "Policy created — add body content below.")
        return redirect("policies:policy_edit", pk=policy.pk)

    return render(
        request,
        "policies/policy_new.html",
        {"templates": templates, **_author_nav("library")},
    )


@login_required
@_author_required
def policy_edit(request, pk):
    policy = get_object_or_404(
        Policy.objects.select_related("template"),
        pk=pk,
    )

    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        if not title:
            messages.error(request, "Enter a policy title.")
            return redirect("policies:policy_edit", pk=policy.pk)

        blocks, err = _parse_body_blocks(request.POST.get("body_json", "[]"))
        if err:
            messages.error(request, err)
            return redirect("policies:policy_edit", pk=policy.pk)

        blocks = _save_block_images(request, blocks, policy.pk)

        policy.title = title
        policy.subtitle = (request.POST.get("subtitle") or "").strip()
        policy.approver = (request.POST.get("approver") or "").strip()
        policy.approved_date = _parse_date(request.POST.get("approved_date"))
        policy.ratified_by = (request.POST.get("ratified_by") or "").strip()
        policy.ratified_date = _parse_date(request.POST.get("ratified_date"))
        policy.reviewer = (request.POST.get("reviewer") or "").strip()
        policy.review_date = _parse_date(request.POST.get("review_date"))
        freq = (request.POST.get("review_frequency") or "").strip()
        if freq in {c[0] for c in REVIEW_FREQUENCY_CHOICES}:
            policy.review_frequency = freq
        status = (request.POST.get("document_status") or "").strip()
        if status in {c[0] for c in DOCUMENT_STATUS_CHOICES}:
            policy.document_status = status
        website = (request.POST.get("on_website") or "").strip()
        if website in {c[0] for c in WEBSITE_CHOICES}:
            policy.on_website = website

        # Next review is always derived from review date + frequency.
        if policy.review_frequency == "live":
            policy.next_review_date = None
        else:
            policy.next_review_date = compute_next_review_date(
                policy.review_date, policy.review_frequency
            )

        quiz_id = (request.POST.get("quiz_form_id") or "").strip()
        if quiz_id.isdigit():
            quiz = (
                FormDefinition.objects.filter(
                    pk=int(quiz_id),
                    is_active=True,
                    purpose__in=[
                        FormDefinition.PURPOSE_POLICY,
                        FormDefinition.PURPOSE_BOTH,
                    ],
                ).first()
            )
            policy.quiz_form = quiz
        else:
            policy.quiz_form = None
        try:
            pass_pct = int(request.POST.get("quiz_pass_percent") or 100)
        except (TypeError, ValueError):
            pass_pct = 100
        policy.quiz_pass_percent = max(0, min(100, pass_pct))

        policy.history_entries = _parse_history_entries(request)

        docx_file = request.FILES.get("docx_import")
        if docx_file:
            imported, docx_err = import_docx_to_blocks(docx_file)
            if docx_err:
                messages.error(request, docx_err)
                return redirect("policies:policy_edit", pk=policy.pk)
            mode = (request.POST.get("docx_mode") or "append").strip()
            if mode == "replace":
                blocks = imported
            else:
                blocks = list(blocks) + list(imported)
            messages.info(
                request,
                f"Imported {len(imported)} block(s) from Word document "
                f"({'replaced' if mode == 'replace' else 'appended'}).",
            )

        policy.body_blocks = blocks
        policy.updated_by = request.user

        action = request.POST.get("action") or "save"
        if action == "publish":
            policy.mark_published()
            policy.refresh_assignment_versions()
            publish_summary = (request.POST.get("history_publish_summary") or "").strip()
            policy.append_history_entry(summary=publish_summary)
            messages.success(request, f"Published “{policy.title}”.")
        else:
            messages.success(request, f"Saved “{policy.title}”.")

        policy.save()

        # Responsible authors (must be policy-author candidates)
        candidate_ids = {u.pk for u in policy_author_candidates()}
        selected_ids = {
            int(uid)
            for uid in request.POST.getlist("owner_ids")
            if str(uid).isdigit() and int(uid) in candidate_ids
        }
        # Always keep at least the current user if nothing valid selected
        if not selected_ids:
            selected_ids = {request.user.pk} if request.user.pk in candidate_ids else set()
        policy.owners.set(selected_ids)

        if request.POST.get("save_and_preview") == "1":
            return redirect("policies:policy_preview", pk=policy.pk)
        return redirect("policies:policy_edit", pk=policy.pk)

    blocks = []
    for item in policy.body_blocks or []:
        block = normalize_body_block(item)
        if block:
            blocks.append(block)

    owner_ids = set(policy.owners.values_list("id", flat=True))
    author_rows = [
        {
            "user": u,
            "name": u.get_full_name() or u.username,
            "selected": u.pk in owner_ids,
        }
        for u in policy_author_candidates()
    ]

    return render(
        request,
        "policies/policy_edit.html",
        {
            "policy": policy,
            "template": policy.template,
            "initial_blocks": blocks,
            "section_types": SECTION_TYPES,
            "review_frequency_choices": REVIEW_FREQUENCY_CHOICES,
            "document_status_choices": DOCUMENT_STATUS_CHOICES,
            "website_choices": WEBSITE_CHOICES,
            "author_rows": author_rows,
            "quiz_forms": _active_policy_quizzes(),
            "history_entries": policy.history_entries or [],
            **_author_nav("library"),
        },
    )


@login_required
@_author_required
def policy_preview(request, pk):
    policy = get_object_or_404(Policy.objects.select_related("template"), pk=pk)
    ctx = policy_preview_context(policy)
    ctx["edit_url"] = "policies:policy_edit"
    ctx["edit_pk"] = policy.pk
    return render(request, "policies/a4_preview.html", ctx)


@login_required
@_author_required
def policy_assign(request, pk):
    policy = get_object_or_404(Policy.objects.select_related("template"), pk=pk)
    staff_users = active_staff_users()
    assigned_ids = set(
        PolicyAssignment.objects.filter(policy=policy).values_list("user_id", flat=True)
    )

    if request.method == "POST":
        if policy.status != Policy.STATUS_PUBLISHED:
            messages.error(request, "Publish the policy before assigning it to staff.")
            return redirect("policies:policy_assign", pk=policy.pk)

        action = request.POST.get("action") or "save"
        if action == "assign_all":
            user_ids = [u.pk for u in staff_users]
        else:
            user_ids = [
                int(uid)
                for uid in request.POST.getlist("user_ids")
                if str(uid).isdigit()
            ]

        added, removed = sync_policy_assignments(
            policy, user_ids, assigned_by=request.user
        )
        messages.success(
            request,
            f"Assignments updated for “{policy.title}” "
            f"(+{added} / −{removed}).",
        )
        return redirect("policies:policy_assign", pk=policy.pk)

    # Ack status per assignee for display
    ack_pairs = set(
        PolicyAcknowledgement.objects.filter(policy=policy).values_list(
            "user_id", "policy_version"
        )
    )
    required = (policy.version or "1.0").strip() or "1.0"
    rows = []
    for user in staff_users:
        is_assigned = user.pk in assigned_ids
        is_done = is_assigned and (user.pk, required) in ack_pairs
        # Also check against their assignment's required_version if different
        if is_assigned and not is_done:
            assignment = PolicyAssignment.objects.filter(
                policy=policy, user=user
            ).first()
            if assignment and (user.pk, assignment.required_version) in ack_pairs:
                is_done = True
        rows.append(
            {
                "user": user,
                "name": user.get_full_name() or user.username,
                "assigned": is_assigned,
                "acknowledged": is_done,
            }
        )

    stats = assignment_stats(policy)
    return render(
        request,
        "policies/policy_assign.html",
        {
            "policy": policy,
            "rows": rows,
            "stats": stats,
            **_author_nav("library"),
        },
    )


@login_required
def policy_read(request, pk):
    if not can_use_policies(request.user):
        messages.error(request, "You do not have access to policies.")
        return redirect("core:dashboard")

    policy = get_object_or_404(
        Policy.objects.select_related("template", "quiz_form"),
        pk=pk,
    )
    if not user_can_read_policy(request.user, policy):
        messages.error(request, "That policy is not assigned to you.")
        return redirect("policies:home")

    assignment = PolicyAssignment.objects.filter(
        policy=policy, user=request.user
    ).first()
    version = (
        assignment.required_version
        if assignment
        else (policy.version or "1.0")
    )
    ack = acknowledgement_for(request.user, policy, version=version)
    needs_ack = bool(assignment) and ack is None
    requires_quiz = needs_ack and quiz_requires_pass(policy)

    quiz_form = None
    quiz_blocks = None
    if requires_quiz:
        quiz_form, quiz_blocks = build_bound_form(
            policy.quiz_form.schema or [],
            filled_by="staff",
        )

    ctx = policy_preview_context(policy)
    ctx.update(
        {
            "mode": "read",
            "assignment": assignment,
            "acknowledgement": ack,
            "needs_ack": needs_ack,
            "requires_quiz": requires_quiz,
            "quiz_form": quiz_form,
            "form_blocks": quiz_blocks,
            "quiz_pass_percent": policy.quiz_pass_percent,
            "required_version": version,
            "is_author": can_author_policies(request.user),
        }
    )
    return render(request, "policies/policy_read.html", ctx)


@login_required
@require_POST
def policy_acknowledge(request, pk):
    if not can_use_policies(request.user):
        messages.error(request, "You do not have access to policies.")
        return redirect("core:dashboard")

    policy = get_object_or_404(
        Policy.objects.select_related("quiz_form"),
        pk=pk,
    )
    if policy.status != Policy.STATUS_PUBLISHED:
        messages.error(request, "Only published policies can be acknowledged.")
        return redirect("policies:home")

    assignment = PolicyAssignment.objects.filter(
        policy=policy, user=request.user
    ).first()
    if not assignment:
        messages.error(request, "That policy is not assigned to you.")
        return redirect("policies:home")

    version = assignment.required_version or policy.version or "1.0"
    if acknowledgement_for(request.user, policy, version=version):
        messages.info(request, "You had already acknowledged this version.")
        return redirect("policies:home")

    submission = None
    score_percent = None
    if quiz_requires_pass(policy):
        form, form_blocks = build_bound_form(
            policy.quiz_form.schema or [],
            filled_by="staff",
            data=request.POST,
        )
        if not form.is_valid():
            messages.error(request, "Please answer all quiz questions.")
            ctx = policy_preview_context(policy)
            ctx.update(
                {
                    "mode": "read",
                    "assignment": assignment,
                    "acknowledgement": None,
                    "needs_ack": True,
                    "requires_quiz": True,
                    "quiz_form": form,
                    "form_blocks": form_blocks,
                    "quiz_pass_percent": policy.quiz_pass_percent,
                    "required_version": version,
                    "is_author": can_author_policies(request.user),
                }
            )
            return render(request, "policies/policy_read.html", ctx)

        answers = form.cleaned_data
        score_percent, correct_count, total = score_quiz(
            policy.quiz_form.schema, answers
        )
        if score_percent < (policy.quiz_pass_percent or 100):
            messages.error(
                request,
                f"Score {score_percent}% — need {policy.quiz_pass_percent}% to pass "
                f"({correct_count}/{total} correct). Please try again.",
            )
            ctx = policy_preview_context(policy)
            ctx.update(
                {
                    "mode": "read",
                    "assignment": assignment,
                    "acknowledgement": None,
                    "needs_ack": True,
                    "requires_quiz": True,
                    "quiz_form": form,
                    "form_blocks": form_blocks,
                    "quiz_pass_percent": policy.quiz_pass_percent,
                    "required_version": version,
                    "is_author": can_author_policies(request.user),
                }
            )
            return render(request, "policies/policy_read.html", ctx)

        submission = FormSubmission.objects.create(
            form_definition=policy.quiz_form,
            answers=answers,
            submitted_by=request.user,
        )

    PolicyAcknowledgement.objects.create(
        policy=policy,
        user=request.user,
        policy_version=version,
        assignment=assignment,
        form_submission=submission,
        score_percent=score_percent,
    )
    if score_percent is not None:
        messages.success(
            request,
            f"Acknowledged “{policy.title}” (version {version}) — quiz score {score_percent}%.",
        )
    else:
        messages.success(
            request,
            f"Acknowledged “{policy.title}” (version {version}).",
        )
    return redirect("policies:home")


@login_required
@_author_required
def compliance(request):
    """Overview: review status + acknowledgement compliance."""
    review = policies_review_status(lead_days=DEFAULT_REVIEW_LEAD_DAYS)
    policies = list(
        Policy.objects.filter(status=Policy.STATUS_PUBLISHED)
        .prefetch_related("owners")
        .order_by("title")
    )
    rows = []
    for policy in policies:
        stats = assignment_stats(policy)
        rows.append(
            {
                "policy": policy,
                "stats": stats,
                "owners": [
                    u.get_full_name() or u.username for u in policy.owners.all()
                ],
            }
        )
    outstanding = list(outstanding_assignments()[:100])
    return render(
        request,
        "policies/compliance.html",
        {
            "review": review,
            "rows": rows,
            "outstanding": outstanding,
            "lead_days": DEFAULT_REVIEW_LEAD_DAYS,
            **_author_nav("compliance"),
        },
    )


@login_required
@_author_required
def compliance_detail(request, pk):
    policy = get_object_or_404(
        Policy.objects.prefetch_related("owners"), pk=pk
    )
    acks = {
        (uid, ver): at
        for uid, ver, at in PolicyAcknowledgement.objects.filter(
            policy=policy
        ).values_list("user_id", "policy_version", "acknowledged_at")
    }
    assignments = list(
        PolicyAssignment.objects.filter(policy=policy)
        .select_related("user")
        .order_by("user__last_name", "user__first_name")
    )
    rows = []
    for assignment in assignments:
        done = (assignment.user_id, assignment.required_version) in acks
        rows.append(
            {
                "assignment": assignment,
                "name": assignment.user.get_full_name() or assignment.user.username,
                "email": user_email(assignment.user) or "",
                "acknowledged": done,
                "acknowledged_at": acks.get(
                    (assignment.user_id, assignment.required_version)
                ),
            }
        )
    stats = assignment_stats(policy)
    return render(
        request,
        "policies/compliance_detail.html",
        {
            "policy": policy,
            "rows": rows,
            "stats": stats,
            "owner_names": [
                u.get_full_name() or u.username for u in policy.owners.all()
            ],
            **_author_nav("compliance"),
        },
    )


@login_required
@_author_required
@require_POST
def remind_ack(request, pk, user_id):
    policy = get_object_or_404(Policy, pk=pk)
    assignment = get_object_or_404(
        PolicyAssignment, policy=policy, user_id=user_id
    )
    if assignment.is_acknowledged():
        messages.info(request, "Already acknowledged — no reminder sent.")
        return redirect("policies:compliance_detail", pk=policy.pk)

    ok, detail = safe_notify(
        notify_policy_ack_reminder, assignment, actor=request.user
    )
    name = assignment.user.get_full_name() or assignment.user.username
    if ok:
        messages.success(request, f"Reminder sent to {name}.")
    else:
        messages.error(request, f"Could not remind {name}: {detail}")
    next_url = request.POST.get("next") or ""
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("policies:compliance_detail", pk=policy.pk)


@login_required
@_author_required
@require_POST
def remind_review(request, pk):
    policy = get_object_or_404(Policy, pk=pk)
    ok, detail = safe_notify(notify_policy_review_due, policy)
    if ok:
        messages.success(request, f"Review reminder sent to owners of “{policy.title}”.")
    else:
        messages.error(request, f"Could not send review reminder: {detail}")
    next_url = request.POST.get("next") or ""
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("policies:compliance")


@login_required
@_author_required
@require_POST
def policy_delete(request, pk):
    policy = get_object_or_404(Policy, pk=pk)
    title = policy.title
    _delete_policy_media(policy)
    policy.delete()
    messages.success(request, f"Deleted “{title}”.")
    return redirect("policies:library")


@login_required
@_author_required
def template_list(request):
    templates = PolicyTemplate.objects.all()
    return render(
        request,
        "policies/template_list.html",
        {"templates": templates, **_author_nav("templates")},
    )


@login_required
@_author_required
def template_edit(request, pk=None):
    template = get_object_or_404(PolicyTemplate, pk=pk) if pk else None

    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        if not name:
            messages.error(request, "Please enter a template name.")
            return _redirect_template_edit(template)

        if template is None:
            template = PolicyTemplate(created_by=request.user)

        template.name = name
        template.description = (request.POST.get("description") or "").strip()
        template.organisation_name = (
            request.POST.get("organisation_name") or ""
        ).strip()
        template.header_text = (request.POST.get("header_text") or "").strip()
        template.footer_text = (request.POST.get("footer_text") or "").strip()
        template.responsibility_text = (
            request.POST.get("responsibility_text") or ""
        ).strip()
        template.is_active = request.POST.get("is_active") == "on"

        if request.POST.get("clear_logo") == "on":
            if template.logo:
                template.logo.delete(save=False)
            template.logo = None
        elif request.FILES.get("logo"):
            if template.pk and template.logo:
                template.logo.delete(save=False)
            template.logo = request.FILES["logo"]

        template.save()
        messages.success(request, f"Template “{template.name}” saved.")
        if request.POST.get("save_and_preview") == "1":
            return redirect("policies:template_preview", pk=template.pk)
        return redirect("policies:template_list")

    if template is None:
        form_data = {
            "name": "",
            "description": "",
            "organisation_name": "West Gate School",
            "header_text": "LEARNING FOR LIFE",
            "footer_text": "",
            "responsibility_text": DEFAULT_RESPONSIBILITY_TEXT,
            "is_active": True,
        }
    else:
        form_data = {
            "name": template.name,
            "description": template.description,
            "organisation_name": template.organisation_name,
            "header_text": template.header_text,
            "footer_text": template.footer_text,
            "responsibility_text": template.responsibility_text
            or DEFAULT_RESPONSIBILITY_TEXT,
            "is_active": template.is_active,
        }

    return render(
        request,
        "policies/template_edit.html",
        {
            "template": template,
            "form_data": form_data,
            "is_new": template is None,
            **_author_nav("templates"),
        },
    )


@login_required
@_author_required
@require_POST
def template_duplicate(request, pk):
    source = get_object_or_404(PolicyTemplate, pk=pk)
    clone = source.clone(created_by=request.user)
    messages.success(request, f"Duplicated as “{clone.name}”.")
    return redirect("policies:template_edit", pk=clone.pk)


@login_required
@_author_required
def template_preview(request, pk):
    template = get_object_or_404(PolicyTemplate, pk=pk)
    ctx = template_preview_context(template)
    ctx["edit_url"] = "policies:template_edit"
    ctx["edit_pk"] = template.pk
    return render(request, "policies/a4_preview.html", ctx)
