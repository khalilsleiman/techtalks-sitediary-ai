from datetime import date

import pytest

from app.services.assignment_rules import assignment_kind, is_valid_due_date
from app.services.workflow import DefectStatus


@pytest.mark.parametrize(
    ("status", "has_current", "expected"),
    [
        (DefectStatus.APPROVED, False, "initial"),
        (DefectStatus.ASSIGNED, True, "reassignment"),
        (DefectStatus.REJECTED, True, "reassignment"),
        (DefectStatus.DRAFT, False, None),
        (DefectStatus.REPAIR_SUBMITTED, True, None),
        (DefectStatus.CLOSED, True, None),
        (DefectStatus.APPROVED, True, None),
        (DefectStatus.ASSIGNED, False, None),
    ],
)
def test_assignment_kind(status, has_current, expected):
    assert assignment_kind(status, has_current) == expected


def test_due_date_cannot_be_in_the_past():
    today = date(2026, 12, 9)
    assert is_valid_due_date(today, today)
    assert is_valid_due_date(date(2026, 12, 20), today)
    assert not is_valid_due_date(date(2026, 12, 8), today)
