"""Pure SDA-14 rules, kept free of the database so they are easy to unit-test."""

from datetime import date
from typing import Literal

from app.services.workflow import DefectStatus

AssignmentKind = Literal["initial", "reassignment"]

# Unresolved work that can be handed to another contractor (PRD R3).
# A pending repair (Repair submitted) must be reviewed first.
REASSIGNABLE = frozenset({DefectStatus.ASSIGNED, DefectStatus.REJECTED})


def assignment_kind(status: DefectStatus, has_current: bool) -> AssignmentKind | None:
    """Which assignment the defect allows now, or None when it allows none."""
    if status == DefectStatus.APPROVED and not has_current:
        return "initial"
    if status in REASSIGNABLE and has_current:
        return "reassignment"
    return None


def is_valid_due_date(due: date, today: date) -> bool:
    return due >= today
