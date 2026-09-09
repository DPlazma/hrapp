"""Attachment helpers for planned absence evidence."""

import os

from django.core.exceptions import SuspiciousFileOperation, ValidationError

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".doc", ".docx"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _upload_has_content(uploaded):
    """Browsers often POST empty file parts (filename="") when nothing is chosen."""
    if not uploaded:
        return False
    name = (getattr(uploaded, "name", None) or "").strip()
    size = getattr(uploaded, "size", None)
    if not name:
        return False
    if size == 0:
        return False
    return True


def validate_evidence_file(uploaded):
    name = (getattr(uploaded, "name", "") or "").strip()
    if not name:
        raise ValidationError("Missing file name.")
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"File type “{ext or 'unknown'}” is not allowed. "
            f"Use: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    size = getattr(uploaded, "size", 0) or 0
    if size > MAX_UPLOAD_BYTES:
        raise ValidationError("File is too large (max 10 MB).")
    return name


def save_uploaded_files(request_obj, user, files, note=""):
    """Save multiple uploaded files onto a PlannedAbsenceRequest."""
    from workflows.models import AbsenceAttachment

    saved = []
    for uploaded in files:
        if not _upload_has_content(uploaded):
            continue
        original = validate_evidence_file(uploaded)
        try:
            att = AbsenceAttachment.objects.create(
                request=request_obj,
                file=uploaded,
                original_name=original,
                uploaded_by=user,
                note=note,
            )
        except SuspiciousFileOperation as exc:
            raise ValidationError(str(exc)) from exc
        saved.append(att)
    return saved
