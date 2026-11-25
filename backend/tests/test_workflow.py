import itertools

import pytest

from app.services.workflow import (
    ALLOWED_TRANSITIONS,
    DefectStatus,
    ForbiddenTransitionError,
    InvalidTransitionError,
    ProjectRole,
    check_transition,
)

ALL_CURRENT = [None, *DefectStatus]
ALL_PAIRS = list(itertools.product(ALL_CURRENT, DefectStatus))


@pytest.mark.parametrize(("current", "new"), ALL_PAIRS)
def test_every_status_pair(current, new):
    required_role = ALLOWED_TRANSITIONS.get((current, new))

    if required_role is None:
        for role in ProjectRole:
            with pytest.raises(InvalidTransitionError):
                check_transition(current, new, role)
        return

    check_transition(current, new, required_role)  
    wrong_role = next(r for r in ProjectRole if r != required_role)
    with pytest.raises(ForbiddenTransitionError):
        check_transition(current, new, wrong_role)


def test_exactly_seven_transitions_are_allowed():
    assert len(ALLOWED_TRANSITIONS) == 7


@pytest.mark.parametrize(
    ("current", "new"),
    [
        (DefectStatus.DRAFT, DefectStatus.CLOSED),
        (DefectStatus.ASSIGNED, DefectStatus.CLOSED),
        (DefectStatus.REJECTED, DefectStatus.CLOSED),
        (DefectStatus.CLOSED, DefectStatus.DRAFT),
        (DefectStatus.CLOSED, DefectStatus.REPAIR_SUBMITTED),
    ],
)
def test_examples_from_tdd_are_blocked(current, new):
    with pytest.raises(InvalidTransitionError):
        check_transition(current, new, ProjectRole.ENGINEER)


def test_contractor_cannot_close_their_own_repair():
    with pytest.raises(ForbiddenTransitionError) as error:
        check_transition(
            DefectStatus.REPAIR_SUBMITTED, DefectStatus.CLOSED, ProjectRole.CONTRACTOR
        )
    assert error.value.http_status == 403


def test_acceptance_scenario_produces_seven_events():
    """Simulates PRD section 6: register, approve, assign, submit,
    contractor close attempt (refused), reject, resubmit, verify."""
    steps = [
        (DefectStatus.DRAFT, ProjectRole.ENGINEER),
        (DefectStatus.APPROVED, ProjectRole.ENGINEER),
        (DefectStatus.ASSIGNED, ProjectRole.ENGINEER),
        (DefectStatus.REPAIR_SUBMITTED, ProjectRole.CONTRACTOR),
        (DefectStatus.CLOSED, ProjectRole.CONTRACTOR),  
        (DefectStatus.REJECTED, ProjectRole.ENGINEER),
        (DefectStatus.REPAIR_SUBMITTED, ProjectRole.CONTRACTOR),
        (DefectStatus.CLOSED, ProjectRole.ENGINEER),
    ]

    current = None
    events = []
    for new, role in steps:
        try:
            check_transition(current, new, role)
        except ForbiddenTransitionError:
            continue 
        events.append((current, new))
        current = new

    assert len(events) == 7
    assert [new for _, new in events] == [
        DefectStatus.DRAFT,
        DefectStatus.APPROVED,
        DefectStatus.ASSIGNED,
        DefectStatus.REPAIR_SUBMITTED,
        DefectStatus.REJECTED,
        DefectStatus.REPAIR_SUBMITTED,
        DefectStatus.CLOSED,
    ]
    assert current == DefectStatus.CLOSED
