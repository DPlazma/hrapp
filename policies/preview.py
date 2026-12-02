"""Shared rendering helpers for policy / template A4 preview."""

from policies.html_utils import content_to_html
from policies.models import (
    DEFAULT_RESPONSIBILITY_TEXT,
    normalize_body_block,
    review_frequency_label,
)


def _paras(text):
    return [p.strip() for p in (text or "").replace("\r\n", "\n").split("\n") if p.strip()]


def _fmt_date(value):
    if not value:
        return "—"
    if hasattr(value, "strftime"):
        return value.strftime("%d %B %Y")
    return str(value)


def _detail_rows_from_policy(policy):
    return [
        [
            ("Approver", policy.approver or "—"),
            ("Date", _fmt_date(policy.approved_date)),
        ],
        [
            ("Ratified by", policy.ratified_by or "—"),
            ("Date", _fmt_date(policy.ratified_date)),
        ],
        [
            ("Reviewer", policy.reviewer or "—"),
            ("Version", policy.version or "—"),
        ],
        [
            ("Review Date", _fmt_date(policy.review_date)),
            ("Review Frequency", review_frequency_label(policy.review_frequency)),
        ],
        [
            ("Status", policy.document_status or "—"),
            ("Next Review Date", _fmt_date(policy.next_review_date)),
        ],
        [
            ("Website", policy.on_website or "—"),
            ("", ""),
        ],
    ]


def _sample_detail_rows():
    return [
        [("Approver", "Headteacher"), ("Date", "—")],
        [("Ratified by", "Approved by Governors"), ("Date", "—")],
        [("Reviewer", "—"), ("Version", "1.0")],
        [("Review Date", "—"), ("Review Frequency", "Annually")],
        [("Status", "Statutory"), ("Next Review Date", "—")],
        [("Website", "Yes"), ("", "")],
    ]


def build_toc_entries(sections):
    """Nested contents entries from section / sub-heading blocks."""
    entries = []
    current = None
    for block in sections:
        stype = block.get("type")
        title = (block.get("title") or "").strip()
        if not title:
            continue
        if stype == "heading_text":
            current = {"title": title, "children": []}
            entries.append(current)
        elif stype == "subheading_text":
            if current is None:
                current = {"title": "—", "children": []}
                entries.append(current)
            current["children"].append(title)
    return entries


def prepare_section_for_display(block):
    """Attach safe HTML for rich-text blocks."""
    prepared = dict(block)
    if prepared.get("type") in {"heading_text", "subheading_text"}:
        prepared["content_html"] = content_to_html(prepared.get("content") or "")
    return prepared


def template_preview_context(template):
    """A4 preview of template shell only (no policy body)."""
    return {
        "mode": "template",
        "template": template,
        "policy": None,
        "sections": [],
        "sample_title": "Policy title (set when writing a policy)",
        "sample_subtitle": "Subtitle (optional)",
        "detail_rows": _sample_detail_rows(),
        "responsibility_text": template.responsibility_text or DEFAULT_RESPONSIBILITY_TEXT,
        "responsibility_paras": _paras(
            template.responsibility_text or DEFAULT_RESPONSIBILITY_TEXT
        ),
        "toc_entries": [],
        "history_entries": [],
        "show_body_placeholder": True,
    }


def policy_preview_context(policy):
    """A4 preview of a written policy."""
    template = policy.template
    sections = []
    for item in policy.body_blocks or []:
        block = normalize_body_block(item)
        if block:
            sections.append(prepare_section_for_display(block))
    return {
        "mode": "policy",
        "template": template,
        "policy": policy,
        "sections": sections,
        "sample_title": policy.title,
        "sample_subtitle": policy.subtitle
        or "Guidelines and procedures for promoting high standards",
        "detail_rows": _detail_rows_from_policy(policy),
        "responsibility_text": template.responsibility_text or DEFAULT_RESPONSIBILITY_TEXT,
        "responsibility_paras": _paras(
            template.responsibility_text or DEFAULT_RESPONSIBILITY_TEXT
        ),
        "toc_entries": build_toc_entries(sections),
        "history_entries": policy.history_entries or [],
        "show_body_placeholder": False,
    }
