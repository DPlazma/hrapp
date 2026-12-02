"""Generic timed workflow case runner (probation and future processes)."""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from core.models import WorkflowRoleConfig
from workflows.models import (
    FormDefinition,
    FormSubmission,
    WorkflowCase,
    WorkflowDefinition,
    WorkflowStepInstance,
)
from workflows.probation import resolve_track
from workflows.wait_timing import (
    PROBATION_WAIT_TRACK_MAP,
    add_wait_duration,
    normalize_wait_config,
)
from workflows.workflow_schema import get_workflow_steps

User = get_user_model()

REMINDER_COOLDOWN = timedelta(days=7)


class EngineError(Exception):
    pass


def resolve_assignee(case, step_def):
    mode = (step_def.get("assignee_mode") or "user").strip()
    subject = case.subject_user
    profile = getattr(subject, "staffprofile", None)
    start_assignees = (case.meta or {}).get("start_assignees") or {}

    if mode == "requester":
        return subject
    if mode == "choose_at_start":
        slot = (step_def.get("start_slot") or step_def.get("id") or "").strip()
        uid = start_assignees.get(slot)
        if uid:
            return User.objects.filter(pk=uid, is_active=True).first()
        # Fall back to profile fields when slot names match
        if slot == "line_manager" and profile:
            return profile.line_manager
        if slot == "pathway_lead" and profile:
            return profile.pathway_lead
        return None
    if mode == "line_manager":
        uid = start_assignees.get("line_manager")
        if uid:
            return User.objects.filter(pk=uid, is_active=True).first()
        return getattr(profile, "line_manager", None) if profile else None
    if mode == "pathway_lead":
        uid = start_assignees.get("pathway_lead")
        if uid:
            return User.objects.filter(pk=uid, is_active=True).first()
        return getattr(profile, "pathway_lead", None) if profile else None
    if mode == "role":
        from workflows.absence_status import pick_covering_user

        role_key = (step_def.get("assignee_role") or "").strip()
        if not role_key:
            return None
        cfg = WorkflowRoleConfig.objects.filter(role_key=role_key).first()
        if not cfg:
            return None
        return pick_covering_user(cfg.assigned_user, cfg.backup_user)
    if mode == "previous":
        prev = (
            case.steps.filter(status=WorkflowStepInstance.STATUS_COMPLETED)
            .exclude(completed_by=None)
            .order_by("-sort_order")
            .first()
        )
        return prev.completed_by if prev else None

    from workflows.absence_status import pick_covering_user

    primary = None
    backup = None
    if step_def.get("assignee_user_id"):
        primary = User.objects.filter(
            pk=step_def["assignee_user_id"], is_active=True
        ).first()
    if step_def.get("backup_user_id"):
        backup = User.objects.filter(
            pk=step_def["backup_user_id"], is_active=True
        ).first()
    return pick_covering_user(primary, backup)


def user_can_complete_step(user, step: WorkflowStepInstance):
    if not user or not user.is_authenticated:
        return False
    if step.assignee_id and step.assignee_id == user.pk:
        return True
    # Role backups / head role
    cfg = step.config or {}
    if cfg.get("assignee_mode") == "role":
        role_key = (cfg.get("assignee_role") or "").strip()
        if role_key:
            role = WorkflowRoleConfig.objects.filter(role_key=role_key).first()
            if role and user in (role.assigned_user, role.backup_user):
                return True
    return False


@transaction.atomic
def start_case(
    *,
    workflow_key,
    subject_user,
    start_date,
    track="",
    created_by=None,
    meta=None,
    start_assignees=None,
):
    if WorkflowCase.objects.filter(
        workflow_key=workflow_key,
        subject_user=subject_user,
        status=WorkflowCase.STATUS_OPEN,
    ).exists():
        raise EngineError("An open case already exists for this person.")

    definition = WorkflowDefinition.get_active(workflow_key)
    steps_def = (
        list(definition.steps)
        if definition and definition.steps
        else get_workflow_steps(workflow_key)
    )
    if not steps_def:
        raise EngineError(f"No workflow definition found for “{workflow_key}”.")

    from workflows.workflow_schema import start_assignee_slots

    required_slots = start_assignee_slots(steps_def)
    assignees = {}
    for key, uid in (start_assignees or {}).items():
        if uid:
            assignees[str(key)] = int(uid)
    missing = [
        slot["label"]
        for slot in required_slots
        if not assignees.get(slot["key"])
    ]
    if missing:
        raise EngineError(
            "Choose who will complete: " + ", ".join(missing) + "."
        )

    track_meta = resolve_track(track) if workflow_key == "probation" else {}
    case_meta = {**(meta or {}), "track_meta": track_meta}
    if assignees:
        case_meta["start_assignees"] = assignees

    case = WorkflowCase.objects.create(
        workflow_key=workflow_key,
        workflow_definition=definition,
        subject_user=subject_user,
        start_date=start_date,
        track=track or "",
        meta=case_meta,
        created_by=created_by,
    )

    instances = []
    for index, step_def in enumerate(steps_def):
        due_at = None
        cfg = dict(step_def)
        if step_def.get("type") == "wait":
            # Probation start-form track can override known wait steps
            if workflow_key == "probation" and track_meta:
                track_field = PROBATION_WAIT_TRACK_MAP.get(step_def.get("id"))
                if track_field and track_meta.get(track_field) is not None:
                    cfg["wait_amount"] = int(track_meta[track_field])
                    cfg["wait_unit"] = "months"
                    cfg["wait_from"] = "case_start"
                    cfg.pop("wait_months_key", None)
                    cfg.pop("wait_months", None)

            wait_cfg = normalize_wait_config(cfg, track_meta=track_meta)
            cfg.update(wait_cfg)
            if wait_cfg["wait_from"] == "case_start":
                due_at = add_wait_duration(
                    start_date, wait_cfg["wait_amount"], wait_cfg["wait_unit"]
                )
            # previous_step: due_at set when the wait activates

        instances.append(
            WorkflowStepInstance(
                case=case,
                step_id=step_def["id"],
                step_type=step_def.get("type") or "form",
                label=step_def.get("label") or step_def["id"],
                sort_order=index,
                status=WorkflowStepInstance.STATUS_PENDING,
                due_at=due_at,
                form_key=(step_def.get("form_key") or "").strip(),
                config=cfg,
            )
        )
    WorkflowStepInstance.objects.bulk_create(instances)

    _activate_next(case)
    return case


def _ordered_steps(case):
    return list(case.steps.order_by("sort_order", "id"))


def _activate_next(case):
    """Find the first incomplete step and activate / auto-run it."""
    steps = _ordered_steps(case)
    for step in steps:
        if step.status in {
            WorkflowStepInstance.STATUS_COMPLETED,
            WorkflowStepInstance.STATUS_SKIPPED,
        }:
            continue
        case.current_step_id = step.step_id
        case.save(update_fields=["current_step_id", "updated_at"])
        _activate_step(case, step)
        return
    # All done
    case.status = WorkflowCase.STATUS_COMPLETED
    case.completed_at = timezone.now()
    case.current_step_id = ""
    case.save(update_fields=["status", "completed_at", "current_step_id", "updated_at"])


def _activate_step(case, step):
    now = timezone.now()
    stype = step.step_type

    if stype == "wait":
        cfg = step.config or {}
        wait_cfg = normalize_wait_config(cfg, track_meta=(case.meta or {}).get("track_meta"))
        # Resolve due date for previous_step waits when first activated
        if not step.due_at or wait_cfg["wait_from"] == "previous_step":
            prev = (
                case.steps.filter(
                    status__in=[
                        WorkflowStepInstance.STATUS_COMPLETED,
                        WorkflowStepInstance.STATUS_SKIPPED,
                    ]
                )
                .exclude(pk=step.pk)
                .order_by("-sort_order")
                .first()
            )
            if wait_cfg["wait_from"] == "previous_step":
                base = (prev.completed_at if prev and prev.completed_at else now)
                step.due_at = add_wait_duration(
                    base, wait_cfg["wait_amount"], wait_cfg["wait_unit"]
                )
            elif not step.due_at:
                step.due_at = add_wait_duration(
                    case.start_date, wait_cfg["wait_amount"], wait_cfg["wait_unit"]
                )

        # Skip wait if due date already passed (or missing)
        if not step.due_at or step.due_at <= now:
            step.status = WorkflowStepInstance.STATUS_SKIPPED
            step.completed_at = now
            step.save(update_fields=["status", "completed_at", "due_at"])
            _activate_next(case)
            return
        step.status = WorkflowStepInstance.STATUS_WAITING
        step.activated_at = now
        step.config = {**cfg, **wait_cfg}
        step.save(update_fields=["status", "activated_at", "due_at", "config"])
        return

    if stype == "close":
        step.status = WorkflowStepInstance.STATUS_COMPLETED
        step.activated_at = now
        step.completed_at = now
        step.save(update_fields=["status", "activated_at", "completed_at"])
        case.status = WorkflowCase.STATUS_COMPLETED
        case.completed_at = now
        case.current_step_id = ""
        case.save(update_fields=["status", "completed_at", "current_step_id", "updated_at"])
        return

    if stype == "notify":
        step.status = WorkflowStepInstance.STATUS_COMPLETED
        step.activated_at = now
        step.completed_at = now
        step.save(update_fields=["status", "activated_at", "completed_at"])
        try:
            from workflows.notifications import (
                _case_email_context,
                send_templated_email,
            )

            cfg = step.config or {}
            tpl = {
                "to_mode": cfg.get("email_to_mode") or "requester",
                "to_user_id": cfg.get("email_to_user_id"),
                "cc_user_id": cfg.get("email_cc_user_id"),
                "subject": cfg.get("email_subject") or "HR Portal notification",
                "body": cfg.get("email_body") or "",
                "importance": cfg.get("email_importance") or "normal",
                "request_read_receipt": bool(cfg.get("email_request_read_receipt")),
            }
            send_templated_email(tpl, _case_email_context(case))
        except Exception:
            pass
        _activate_next(case)
        return

    # form / review
    assignee = resolve_assignee(case, step.config or {})
    step.assignee = assignee
    step.status = WorkflowStepInstance.STATUS_ACTIVE
    step.activated_at = now
    if not step.due_at:
        # Soft due: 14 days after activation for human steps
        step.due_at = now + timedelta(days=14)
    step.save(update_fields=["assignee", "status", "activated_at", "due_at"])
    try:
        from workflows.case_notifications import notify_step_activated

        notify_step_activated(case, step)
    except Exception:
        pass


def complete_wait_if_due(case, when=None):
    when = when or timezone.now()
    step = (
        case.steps.filter(
            status=WorkflowStepInstance.STATUS_WAITING,
            step_type="wait",
        )
        .order_by("sort_order")
        .first()
    )
    if not step:
        return False
    if step.due_at and step.due_at > when:
        return False
    step.status = WorkflowStepInstance.STATUS_COMPLETED
    step.completed_at = when
    step.save(update_fields=["status", "completed_at"])
    _activate_next(case)
    return True


@transaction.atomic
def complete_form_step(case, step, *, user, answers, form_def):
    if step.status != WorkflowStepInstance.STATUS_ACTIVE:
        raise EngineError("This step is not active.")
    if step.case_id != case.pk:
        raise EngineError("Step does not belong to this case.")
    if not user_can_complete_step(user, step):
        raise EngineError("You are not assigned to this step.")

    submission = FormSubmission.objects.create(
        form_definition=form_def,
        answers=answers,
        submitted_by=user,
    )
    step.form_submission = submission
    step.status = WorkflowStepInstance.STATUS_COMPLETED
    step.completed_at = timezone.now()
    step.completed_by = user
    step.save(
        update_fields=[
            "form_submission",
            "status",
            "completed_at",
            "completed_by",
        ]
    )
    _activate_next(case)
    return step


@transaction.atomic
def complete_review_step(case, step, *, user, action, notes=""):
    if step.status != WorkflowStepInstance.STATUS_ACTIVE:
        raise EngineError("This step is not active.")
    if not user_can_complete_step(user, step):
        raise EngineError("You are not assigned to this step.")

    actions = (step.config or {}).get("actions") or []
    if action not in actions and action not in {"approve", "decline", "forward", "close"}:
        raise EngineError("Invalid action.")

    step.notes = (notes or "").strip()
    cfg = dict(step.config or {})
    cfg["decision"] = action
    step.config = cfg
    step.status = WorkflowStepInstance.STATUS_COMPLETED
    step.completed_at = timezone.now()
    step.completed_by = user
    step.save(update_fields=["notes", "config", "status", "completed_at", "completed_by"])

    if action == "decline":
        case.status = WorkflowCase.STATUS_CANCELLED
        case.outcome = "declined"
        case.outcome_notes = step.notes
        case.completed_at = timezone.now()
        case.current_step_id = ""
        case.save(
            update_fields=[
                "status",
                "outcome",
                "outcome_notes",
                "completed_at",
                "current_step_id",
                "updated_at",
            ]
        )
        _send_case_decision_email(case, step, user=user, action=action)
        return step

    if action == "approve":
        case.outcome = "passed"
        case.outcome_notes = step.notes
        case.save(update_fields=["outcome", "outcome_notes", "updated_at"])

    _send_case_decision_email(case, step, user=user, action=action)
    _activate_next(case)
    return step


def _send_case_decision_email(case, step, *, user, action):
    try:
        from workflows.notifications import (
            _case_email_context,
            send_review_action_email,
        )

        decision_label = (action or "").replace("_", " ").title()
        ctx = _case_email_context(
            case, user, decision=decision_label, notes=step.notes or ""
        )
        send_review_action_email(
            case.workflow_key,
            step.step_id,
            action,
            ctx,
            step_config=step.config,
        )
    except Exception:
        pass


@transaction.atomic
def cancel_case(case, *, user=None, reason=""):
    case.status = WorkflowCase.STATUS_CANCELLED
    case.outcome = "cancelled"
    case.outcome_notes = (reason or "").strip()
    case.completed_at = timezone.now()
    case.current_step_id = ""
    case.save(
        update_fields=[
            "status",
            "outcome",
            "outcome_notes",
            "completed_at",
            "current_step_id",
            "updated_at",
        ]
    )
    case.steps.filter(
        status__in=[
            WorkflowStepInstance.STATUS_PENDING,
            WorkflowStepInstance.STATUS_WAITING,
            WorkflowStepInstance.STATUS_ACTIVE,
        ]
    ).update(status=WorkflowStepInstance.STATUS_SKIPPED, completed_at=timezone.now())


def process_due_cases(when=None):
    """Advance waiting steps whose due date has passed. Returns count advanced."""
    when = when or timezone.now()
    advanced = 0
    waiting = WorkflowStepInstance.objects.filter(
        status=WorkflowStepInstance.STATUS_WAITING,
        step_type="wait",
        due_at__lte=when,
        case__status=WorkflowCase.STATUS_OPEN,
    ).select_related("case")
    seen = set()
    for step in waiting:
        if step.case_id in seen:
            continue
        seen.add(step.case_id)
        if complete_wait_if_due(step.case, when=when):
            advanced += 1
    return advanced


def active_steps_for_user(user):
    return (
        WorkflowStepInstance.objects.filter(
            status=WorkflowStepInstance.STATUS_ACTIVE,
            case__status=WorkflowCase.STATUS_OPEN,
        )
        .filter(
            # assigned to user OR user is staff (shown separately)
            assignee=user,
        )
        .select_related("case", "case__subject_user", "assignee")
        .order_by("due_at", "id")
    )


def prior_form_packs(case, for_step=None):
    """
    Completed form/review steps for the “earlier answers” pack.

    If for_step is set, filter using that step’s show_prior* config.
    """
    rows = []
    completed = list(
        case.steps.filter(
            status=WorkflowStepInstance.STATUS_COMPLETED,
            step_type__in=["form", "review"],
        )
        .select_related(
            "form_submission",
            "form_submission__form_definition",
            "completed_by",
        )
        .order_by("sort_order", "id")
    )

    mode = "all"
    selected_ids = set()
    include_answers = True
    include_decisions = True
    if for_step is not None:
        cfg = for_step.config or {}
        default_mode = "all" if for_step.step_type == "review" else "off"
        mode = (cfg.get("show_prior") or default_mode).strip() or default_mode
        if mode == "off":
            return []
        selected_ids = {
            str(x) for x in (cfg.get("show_prior_step_ids") or []) if x
        }
        include_answers = cfg.get("show_prior_answers", True)
        include_decisions = cfg.get("show_prior_decisions", True)

    for step in completed:
        if for_step is not None and step.sort_order >= for_step.sort_order:
            continue
        if mode == "selected" and step.step_id not in selected_ids:
            continue

        schema = []
        answers = {}
        if step.form_submission_id and include_answers:
            answers = step.form_submission.answers or {}
            if step.form_submission.form_definition_id:
                schema = step.form_submission.form_definition.schema or []

        decision = None
        if step.step_type == "review" and include_decisions:
            decision = {
                "action": (step.config or {}).get("decision") or "",
                "notes": step.notes or "",
            }
        elif step.step_type == "form" and not include_answers:
            continue
        elif (
            step.step_type == "review"
            and not include_decisions
            and not (include_answers and step.form_submission_id)
        ):
            continue

        if (
            step.step_type == "form"
            and include_answers
            and not answers
            and not schema
        ):
            # Still show empty pack so the step is visible
            pass

        rows.append(
            {
                "step": step,
                "schema": schema,
                "answers": answers,
                "decision": decision,
                "show_answers": bool(include_answers and step.form_submission_id),
            }
        )
    return rows


def get_form_def_for_step(step):
    key = (step.form_key or "").strip()
    if not key:
        key = (step.config or {}).get("form_key") or ""
    if not key:
        return None
    return FormDefinition.get_active(key) or FormDefinition.get_active_by_key(key)
