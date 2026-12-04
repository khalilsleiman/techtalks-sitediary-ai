"""Unit tests for the pure workflow rules and request schema."""

import uuid
from datetime import date

import pytest
from pydantic import ValidationError

from app.schemas import AssignDefectRequest
from app.workflow import (
    AssignmentKind,
    DefectStatus,
    action_label,
    area_label,
    assignment_kind,
    is_valid_due_date,
    needs_action,
)


@pytest.mark.parametrize(
    ("status", "has_current", "expected"),
    [
        (DefectStatus.APPROVED, False, AssignmentKind.INITIAL),
        (DefectStatus.ASSIGNED, True, AssignmentKind.REASSIGNMENT),
        (DefectStatus.REJECTED, True, AssignmentKind.REASSIGNMENT),
        (DefectStatus.DRAFT, False, None),
        (DefectStatus.REPAIR_SUBMITTED, True, None),
        (DefectStatus.CLOSED, True, None),
        (DefectStatus.APPROVED, True, None),  # inconsistent data is refused
        (DefectStatus.ASSIGNED, False, None),
    ],
)
def test_assignment_kind(status, has_current, expected):
    assert assignment_kind(status, has_current) is expected


def test_needs_action():
    assert needs_action(DefectStatus.ASSIGNED)
    assert needs_action(DefectStatus.REJECTED)
    assert not needs_action(DefectStatus.REPAIR_SUBMITTED)
    assert not needs_action(DefectStatus.CLOSED)


def test_action_labels():
    assert action_label(DefectStatus.ASSIGNED) == "Needs repair"
    assert action_label(DefectStatus.REJECTED) == "Needs resubmission"
    assert action_label(DefectStatus.REPAIR_SUBMITTED) == "Waiting for engineer review"


def test_due_date_rule():
    today = date(2026, 12, 1)
    assert is_valid_due_date(date(2026, 12, 1), today)
    assert is_valid_due_date(date(2026, 12, 15), today)
    assert not is_valid_due_date(date(2026, 11, 30), today)


def test_area_label_skips_empty_parts():
    assert area_label("Block A", "Floor 3", None, " ") == "Block A / Floor 3"


def test_assign_request_valid():
    req = AssignDefectRequest.model_validate(
        {"contractor_id": str(uuid.uuid4()), "due_date": "2026-12-20", "expected_version": 2}
    )
    assert req.due_date == date(2026, 12, 20)


@pytest.mark.parametrize(
    "body",
    [
        {"due_date": "2026-12-20", "expected_version": 2},  # no contractor
        {"contractor_id": "not-a-uuid", "due_date": "2026-12-20", "expected_version": 2},
        {"contractor_id": str(uuid.uuid4()), "expected_version": 2},  # no due date
        {"contractor_id": str(uuid.uuid4()), "due_date": "2026-12-20", "expected_version": 0},
        {"contractor_id": str(uuid.uuid4()), "due_date": "2026-12-20", "expected_version": 2, "status": "Closed"},
    ],
)
def test_assign_request_invalid(body):
    with pytest.raises(ValidationError):
        AssignDefectRequest.model_validate(body)
