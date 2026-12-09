from app.services.dashboard_rules import action_label, area_label, needs_action
from app.services.workflow import DefectStatus


def test_needs_action():
    assert needs_action(DefectStatus.ASSIGNED)
    assert needs_action(DefectStatus.REJECTED)
    assert not needs_action(DefectStatus.REPAIR_SUBMITTED)
    assert not needs_action(DefectStatus.CLOSED)


def test_action_labels():
    assert action_label(DefectStatus.ASSIGNED) == "Needs repair"
    assert action_label(DefectStatus.REJECTED) == "Needs resubmission"
    assert action_label(DefectStatus.REPAIR_SUBMITTED) == "Waiting for engineer review"
    assert action_label(DefectStatus.CLOSED) == "Verified"


def test_area_label_skips_empty_parts():
    assert area_label("Block A", "Floor 3", None, " ") == "Block A / Floor 3"
    assert area_label("East block", None, None, None) == "East block"
