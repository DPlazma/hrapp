"""Import .docx files into policy body_blocks."""

from __future__ import annotations

import uuid
from io import BytesIO

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph

from policies.html_utils import sanitize_policy_html
from policies.models import normalize_body_block


def _new_id():
    return uuid.uuid4().hex[:12]


def _para_style_name(paragraph):
    try:
        name = (paragraph.style and paragraph.style.name) or ""
    except Exception:
        name = ""
    return name.lower()


def _heading_level(paragraph):
    style = _para_style_name(paragraph)
    if style.startswith("heading 1") or style == "title":
        return 1
    if style.startswith("heading"):
        # Heading 2, Heading 3, …
        return 2
    return 0


def _runs_to_html(paragraph):
    parts = []
    for run in paragraph.runs:
        text = (run.text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if not text:
            continue
        if run.bold:
            text = f"<strong>{text}</strong>"
        if run.italic:
            text = f"<em>{text}</em>"
        if run.underline:
            text = f"<u>{text}</u>"
        parts.append(text)
    return "".join(parts).strip()


def _flush_text_block(blocks, title, level, paragraphs_html):
    content = sanitize_policy_html("".join(f"<p>{p}</p>" for p in paragraphs_html if p))
    block = normalize_body_block(
        {
            "id": _new_id(),
            "type": "subheading_text" if level >= 2 else "heading_text",
            "title": (title or "Imported content").strip() or "Imported content",
            "content": content,
        }
    )
    if block:
        blocks.append(block)


def _table_to_block(table):
    rows = []
    for row in table.rows:
        cells = []
        for cell in row.cells:
            text = " ".join((p.text or "").strip() for p in cell.paragraphs).strip()
            cells.append(text)
        if any(cells):
            rows.append(cells)
    if not rows:
        return None
    headers = rows[0]
    body = rows[1:] if len(rows) > 1 else [[""] * len(headers)]
    return normalize_body_block(
        {
            "id": _new_id(),
            "type": "table",
            "title": "Table",
            "headers": headers,
            "rows": body,
        }
    )


def _iter_block_items(parent):
    """Yield paragraphs and tables in document order."""
    parent_elm = parent.element.body
    for child in parent_elm.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, parent)
        elif child.tag == qn("w:tbl"):
            yield DocxTable(child, parent)


def import_docx_to_blocks(file_obj):
    """
    Parse an uploaded .docx into a list of normalized body_blocks.

    Returns (blocks, error_message). error_message is None on success.
    """
    try:
        raw = file_obj.read() if hasattr(file_obj, "read") else file_obj
        document = Document(BytesIO(raw))
    except Exception as exc:
        return None, f"Could not read Word document: {exc}"

    blocks = []
    current_title = None
    current_level = 1
    current_paras = []

    for item in _iter_block_items(document):
        if isinstance(item, DocxTable):
            if current_title is not None or current_paras:
                _flush_text_block(blocks, current_title or "Imported content", current_level, current_paras)
                current_title = None
                current_paras = []
                current_level = 1
            table_block = _table_to_block(item)
            if table_block:
                blocks.append(table_block)
            continue

        text = (item.text or "").strip()
        html = _runs_to_html(item)
        level = _heading_level(item)
        if level:
            if current_title is not None or current_paras:
                _flush_text_block(
                    blocks, current_title or "Imported content", current_level, current_paras
                )
            current_title = text or "Section"
            current_level = level
            current_paras = []
            continue

        if not text and not html:
            continue
        if current_title is None and not current_paras:
            current_title = "Imported content"
            current_level = 1
        current_paras.append(html or text)

    if current_title is not None or current_paras:
        _flush_text_block(
            blocks, current_title or "Imported content", current_level, current_paras
        )

    if not blocks:
        return None, "No readable content found in that Word document."

    return blocks, None
