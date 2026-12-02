"""Score policy acknowledgement quizzes from FormDefinition schemas."""


def _normalize_answer(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return sorted(str(v).strip().lower() for v in value)
    return str(value).strip().lower()


def scoreable_fields(schema):
    """Fields that contribute to the quiz score (have a correct_answer)."""
    fields = []
    for field in schema or []:
        if not isinstance(field, dict):
            continue
        if field.get("type") in {"section_heading", "help_text"}:
            continue
        correct = field.get("correct_answer")
        if correct is None or correct == "":
            continue
        if not field.get("id"):
            continue
        fields.append(field)
    return fields


def score_quiz(schema, answers):
    """
    Return (percent, correct_count, total_scoreable).

    Only fields with ``correct_answer`` count. If none are scoreable, percent is 100.
    """
    answers = answers or {}
    fields = scoreable_fields(schema)
    if not fields:
        return 100, 0, 0

    correct_count = 0
    for field in fields:
        fid = field["id"]
        expected = _normalize_answer(field.get("correct_answer"))
        given = _normalize_answer(answers.get(fid))
        if expected == given:
            correct_count += 1
    percent = int(round(100 * correct_count / len(fields)))
    return percent, correct_count, len(fields)


def quiz_requires_pass(policy):
    form = policy.quiz_form
    if not form or not form.is_active:
        return False
    return form.purpose in {"policy", "both"}
