"""Probation tracks and default timed-workflow step templates."""

from copy import deepcopy
from calendar import monthrange
from datetime import date


PROBATION_TRACKS = {
    "6_6": {
        "label": "6 + 6 months (standard)",
        "manager_months": 6,
        "leader_months": 12,
        "final_months": 12,
    },
    "3_3": {
        "label": "3 + 3 months (final at 12)",
        "manager_months": 3,
        "leader_months": 6,
        "final_months": 12,
    },
}

DEFAULT_PROBATION_MANAGER_FORM = [
    {
        "id": "overall_progress",
        "type": "single_choice",
        "label": "Overall progress so far",
        "filled_by": "staff",
        "required": True,
        "options": ["Exceeding expectations", "Meeting expectations", "Needs support"],
    },
    {
        "id": "strengths",
        "type": "long_text",
        "label": "Key strengths",
        "filled_by": "staff",
        "required": True,
    },
    {
        "id": "development",
        "type": "long_text",
        "label": "Areas for development / support",
        "filled_by": "staff",
        "required": True,
    },
    {
        "id": "recommend_continue",
        "type": "yes_no",
        "label": "Recommend continuing probation as planned?",
        "filled_by": "staff",
        "required": True,
    },
]

DEFAULT_PROBATION_LEADER_FORM = [
    {
        "id": "overall_assessment",
        "type": "single_choice",
        "label": "Overall assessment",
        "filled_by": "staff",
        "required": True,
        "options": ["Exceeding expectations", "Meeting expectations", "Needs support"],
    },
    {
        "id": "evidence",
        "type": "long_text",
        "label": "Evidence and comments",
        "filled_by": "staff",
        "required": True,
    },
    {
        "id": "ready_for_final",
        "type": "yes_no",
        "label": "Ready for final probation meeting with Head?",
        "filled_by": "staff",
        "required": True,
    },
]


def add_months(start: date, months: int) -> date:
    if months <= 0:
        return start
    year = start.year + (start.month - 1 + months) // 12
    month = (start.month - 1 + months) % 12 + 1
    day = min(start.day, monthrange(year, month)[1])
    return date(year, month, day)


def track_choices():
    return [(key, meta["label"]) for key, meta in PROBATION_TRACKS.items()]


def resolve_track(track_key: str) -> dict:
    return deepcopy(PROBATION_TRACKS.get(track_key) or PROBATION_TRACKS["6_6"])


def default_probation_steps():
    """
    Timed probation template.

    Waits use standard amount + unit from case start. Choosing 6+6 vs 3+3
    on the start form still adjusts these three waits via track metadata.
    """
    return [
        {
            "id": "wait_manager",
            "type": "wait",
            "label": "Wait until mid-probation review",
            "wait_amount": 6,
            "wait_unit": "months",
            "wait_from": "case_start",
            "assignee_mode": "user",
            "assignee_user_id": None,
            "backup_user_id": None,
            "form_key": "",
            "actions": [],
            "capture": [],
            "notes": "",
        },
        {
            "id": "manager_review",
            "type": "form",
            "label": "Line manager probation review",
            "assignee_mode": "choose_at_start",
            "start_slot": "line_manager",
            "start_slot_label": "Line manager",
            "assignee_user_id": None,
            "backup_user_id": None,
            "form_key": "probation_manager",
            "actions": [],
            "capture": [],
            "notes": "Person is chosen when HR starts probation.",
        },
        {
            "id": "wait_leader",
            "type": "wait",
            "label": "Wait until pathway lead review",
            "wait_amount": 12,
            "wait_unit": "months",
            "wait_from": "case_start",
            "assignee_mode": "user",
            "assignee_user_id": None,
            "backup_user_id": None,
            "form_key": "",
            "actions": [],
            "capture": [],
            "notes": "",
        },
        {
            "id": "leader_review",
            "type": "form",
            "label": "Pathway lead probation review",
            "assignee_mode": "choose_at_start",
            "start_slot": "pathway_lead",
            "start_slot_label": "Pathway lead",
            "assignee_user_id": None,
            "backup_user_id": None,
            "form_key": "probation_leader",
            "actions": [],
            "capture": [],
            "notes": "Person is chosen when HR starts probation.",
        },
        {
            "id": "wait_final",
            "type": "wait",
            "label": "Wait until final probation meeting",
            "wait_amount": 12,
            "wait_unit": "months",
            "wait_from": "case_start",
            "assignee_mode": "user",
            "assignee_user_id": None,
            "backup_user_id": None,
            "form_key": "",
            "actions": [],
            "capture": [],
            "notes": "Skipped automatically if already due when reached.",
        },
        {
            "id": "head_final",
            "type": "review",
            "label": "Head Teacher final probation meeting",
            "assignee_mode": "role",
            "assignee_role": "head_teacher",
            "assignee_user_id": None,
            "backup_user_id": None,
            "form_key": "",
            "actions": ["approve", "decline"],
            "capture": ["comments"],
            "notes": "Head sees earlier forms (configured on this step), then signs off.",
            "show_prior": "all",
            "show_prior_answers": True,
            "show_prior_decisions": True,
            "show_prior_step_ids": [],
        },
        {
            "id": "close",
            "type": "close",
            "label": "Close probation",
            "assignee_mode": "user",
            "assignee_user_id": None,
            "backup_user_id": None,
            "form_key": "",
            "actions": [],
            "capture": [],
            "notes": "",
        },
    ]
