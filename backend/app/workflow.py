"""Defect workflow rules shared by the API.

This module has no FastAPI or database imports, so the rules can be
unit-tested on their own (see tests/test_workflow.py).
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum


class DefectStatus(StrEnum):
    DRAFT = "Draft"
    APPROVED = "Approved"
    ASSIGNED = "Assigned"
    REPAIR_SUBMITTED = "Repair submitted"
    REJECTED = "Rejected"
    CLOSED = "Closed"


class ProjectRole(StrEnum):
    ENGINEER = "engineer"
    CONTRACTOR = "contractor"


class AssignmentKind(StrEnum):
    INITIAL = "initial"
    REASSIGNMENT = "reassignment"


# Only an Approved defect can receive its first assignment (TDD 7.2, API-12).
INITIAL_ASSIGNMENT_STATUSES = frozenset({DefectStatus.APPROVED})

# Unresolved work that may be handed to another contractor (PRD R3).
# "Repair submitted" is left out on purpose: a pending attempt must be
# reviewed first. Add it here if the team decides otherwise.
REASSIGNMENT_STATUSES = frozenset({DefectStatus.ASSIGNED, DefectStatus.REJECTED})

# Statuses where the contractor has work to do.
NEEDS_ACTION_STATUSES = frozenset({DefectStatus.ASSIGNED, DefectStatus.REJECTED})


def assignment_kind(status: DefectStatus, has_current_assignment: bool) -> AssignmentKind | None:
    """Return the kind of assignment allowed for this defect, or None if none is allowed."""
    if status in INITIAL_ASSIGNMENT_STATUSES and not has_current_assignment:
        return AssignmentKind.INITIAL
    if status in REASSIGNMENT_STATUSES and has_current_assignment:
        return AssignmentKind.REASSIGNMENT
    return None


def needs_action(status: DefectStatus) -> bool:
    """True when the contractor must submit a repair (first attempt or resubmission)."""
    return status in NEEDS_ACTION_STATUSES


def action_label(status: DefectStatus) -> str:
    """Short text the contractor dashboard shows next to each defect."""
    labels = {
        DefectStatus.ASSIGNED: "Needs repair",
        DefectStatus.REJECTED: "Needs resubmission",
        DefectStatus.REPAIR_SUBMITTED: "Waiting for engineer review",
        DefectStatus.CLOSED: "Verified",
    }
    return labels.get(status, status.value)


def is_valid_due_date(due: date, today: date) -> bool:
    """A due date may be today or later, never in the past."""
    return due >= today


def area_label(building: str, floor: str | None, room: str | None, grid_line: str | None) -> str:
    """Build the area path shown in lists, e.g. 'Block A / Floor 3 / Bedroom'."""
    parts = [building, floor, room, grid_line]
    return " / ".join(p.strip() for p in parts if p and p.strip())
