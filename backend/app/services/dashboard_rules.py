"""Pure SDA-15 rules for the contractor dashboard."""

from app.services.workflow import DefectStatus

# Statuses where the contractor has repair work to do.
NEEDS_ACTION = frozenset({DefectStatus.ASSIGNED, DefectStatus.REJECTED})

ACTION_LABELS = {
    DefectStatus.ASSIGNED: "Needs repair",
    DefectStatus.REJECTED: "Needs resubmission",
    DefectStatus.REPAIR_SUBMITTED: "Waiting for engineer review",
    DefectStatus.CLOSED: "Verified",
}


def needs_action(status: DefectStatus) -> bool:
    return status in NEEDS_ACTION


def action_label(status: DefectStatus) -> str:
    return ACTION_LABELS.get(status, status.value)


def area_label(
    building: str, floor: str | None, room: str | None, grid_line: str | None
) -> str:
    """'Block A / Floor 3 / Bedroom', skipping empty parts."""
    parts = (building, floor, room, grid_line)
    return " / ".join(p.strip() for p in parts if p and p.strip())
