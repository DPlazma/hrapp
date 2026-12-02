"""Helpers for policy assignments and acknowledgements."""

from django.db.models import Exists, OuterRef

from policies.models import Policy, PolicyAcknowledgement, PolicyAssignment
from staff.models import StaffProfile


def active_staff_users():
    """Users with an active StaffProfile, ordered for pickers."""
    return [
        sp.user
        for sp in StaffProfile.objects.select_related("user")
        .filter(user__is_active=True)
        .order_by("user__last_name", "user__first_name", "user__username")
    ]


def assignments_for_user(user):
    """Published-policy assignments for a user, with ack status."""
    if not user or not user.is_authenticated:
        return [], []

    acks = PolicyAcknowledgement.objects.filter(
        user=user,
        policy_id=OuterRef("policy_id"),
        policy_version=OuterRef("required_version"),
    )
    qs = (
        PolicyAssignment.objects.filter(
            user=user,
            policy__status=Policy.STATUS_PUBLISHED,
        )
        .select_related("policy", "policy__template")
        .annotate(is_complete=Exists(acks))
        .order_by("is_complete", "policy__title")
    )
    outstanding = []
    completed = []
    for row in qs:
        if row.is_complete:
            completed.append(row)
        else:
            outstanding.append(row)
    return outstanding, completed


def outstanding_count_for_user(user):
    outstanding, _ = assignments_for_user(user)
    return len(outstanding)


def sync_policy_assignments(policy, user_ids, *, assigned_by=None):
    """
    Set the assignee list for a policy to exactly user_ids.
    Returns (added_count, removed_count).
    """
    user_ids = {int(uid) for uid in user_ids}
    existing = {
        a.user_id: a
        for a in PolicyAssignment.objects.filter(policy=policy)
    }
    version = (policy.version or "1.0").strip() or "1.0"
    added = 0
    for uid in user_ids:
        if uid in existing:
            assignment = existing[uid]
            if assignment.required_version != version:
                assignment.required_version = version
                assignment.save(update_fields=["required_version"])
            continue
        PolicyAssignment.objects.create(
            policy=policy,
            user_id=uid,
            required_version=version,
            assigned_by=assigned_by,
        )
        added += 1

    to_remove = [uid for uid in existing if uid not in user_ids]
    removed = 0
    if to_remove:
        removed, _ = PolicyAssignment.objects.filter(
            policy=policy, user_id__in=to_remove
        ).delete()
    return added, removed


def user_can_read_policy(user, policy):
    """Assigned staff, or policy authors, can open a published policy."""
    from policies.access import can_author_policies

    if not user or not user.is_authenticated:
        return False
    if policy.status != Policy.STATUS_PUBLISHED and not can_author_policies(user):
        return False
    if can_author_policies(user):
        return True
    return PolicyAssignment.objects.filter(policy=policy, user=user).exists()


def acknowledgement_for(user, policy, version=None):
    version = version or policy.version
    return (
        PolicyAcknowledgement.objects.filter(
            policy=policy,
            user=user,
            policy_version=version,
        )
        .order_by("-acknowledged_at")
        .first()
    )


def assignment_stats(policy):
    """Return counts for library/assign UI."""
    assignments = list(
        PolicyAssignment.objects.filter(policy=policy).only(
            "id", "required_version", "user_id"
        )
    )
    total = len(assignments)
    if not total:
        return {"assigned": 0, "acknowledged": 0, "outstanding": 0}
    ack_pairs = set(
        PolicyAcknowledgement.objects.filter(policy=policy).values_list(
            "user_id", "policy_version"
        )
    )
    done = sum(
        1
        for a in assignments
        if (a.user_id, a.required_version) in ack_pairs
    )
    return {
        "assigned": total,
        "acknowledged": done,
        "outstanding": total - done,
    }
