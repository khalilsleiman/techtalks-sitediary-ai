"""SDA-17 acceptance criteria: engineers reject or verify repairs."""

from uuid import uuid4

from sqlalchemy import select

from app.models.defect_status_history import DefectStatusHistory
from app.models.repair_submission import RepairSubmission
from tests.test_contractor_dashboard import site  # noqa: F401  (reuse the fixture)
from tests.test_repair_submission import assigned, submit


def submitted(client, site):
    """A defect with one pending repair; the engineer session is active."""
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    data = submit(client, site, defect_id, 3, notes="Fixed").json()["data"]
    site["as_engineer"]()
    return defect_id, data["submission_id"]


def review(client, site, defect_id, submission_id, decision, version, reason=None):
    body = {"decision": decision, "expected_version": version}
    if reason is not None:
        body["rejection_reason"] = reason
    return client.put(
        f"/defects/{defect_id}/repair-submissions/{submission_id}/review",
        json=body,
        headers={"X-CSRF-Token": site["csrf"](), "Idempotency-Key": str(uuid4())},
    )


def last_event(db_session, defect_id):
    return db_session.scalars(
        select(DefectStatusHistory)
        .where(DefectStatusHistory.defect_id == defect_id)
        .order_by(DefectStatusHistory.sequence_no.desc())
    ).first()


def test_engineer_rejects_with_reason(client, site, db_session):
    defect_id, submission_id = submitted(client, site)
    response = review(client, site, defect_id, submission_id, "Rejected", 4, "Crack still visible")

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert (data["status"], data["decision"], data["version"]) == ("Rejected", "Rejected", 5)
    assert data["rejection_reason"] == "Crack still visible"

    event = last_event(db_session, defect_id)
    assert (event.previous_status, event.new_status) == ("Repair submitted", "Rejected")
    assert str(event.submission_id) == submission_id
    assert str(event.actor_id) == data["reviewed_by"]


def test_rejection_needs_a_reason(client, site):
    defect_id, submission_id = submitted(client, site)
    assert review(client, site, defect_id, submission_id, "Rejected", 4).status_code == 422
    assert review(client, site, defect_id, submission_id, "Rejected", 4, "   ").status_code == 422


def test_engineer_verifies_and_closes(client, site, db_session):
    defect_id, submission_id = submitted(client, site)
    response = review(client, site, defect_id, submission_id, "Verified", 4)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert (data["status"], data["decision"], data["rejection_reason"]) == ("Closed", "Verified", None)
    assert last_event(db_session, defect_id).new_status == "Closed"


def test_verification_takes_no_reason(client, site):
    defect_id, submission_id = submitted(client, site)
    assert review(client, site, defect_id, submission_id, "Verified", 4, "ok").status_code == 422


def test_contractor_cannot_review(client, site):
    defect_id, submission_id = submitted(client, site)
    site["view_as"]("contractor1")
    for decision, reason in (("Verified", None), ("Rejected", "no")):
        assert review(client, site, defect_id, submission_id, decision, 4, reason).status_code == 403


def test_decision_is_final(client, site):
    defect_id, submission_id = submitted(client, site)
    assert review(client, site, defect_id, submission_id, "Verified", 4).status_code == 200
    assert review(client, site, defect_id, submission_id, "Rejected", 5, "late").status_code == 409


def test_stale_version_is_rejected(client, site):
    defect_id, submission_id = submitted(client, site)
    assert review(client, site, defect_id, submission_id, "Verified", 3).status_code == 409


def test_rejected_defect_accepts_new_attempt_and_keeps_old(client, site, db_session):
    defect_id, first_id = submitted(client, site)
    assert review(client, site, defect_id, first_id, "Rejected", 4, "Redo it").status_code == 200

    site["view_as"]("contractor1")
    second = submit(client, site, defect_id, 5, notes="Second try")
    assert second.status_code == 201, second.text
    assert second.json()["data"]["attempt_no"] == 2

    attempts = client.get(f"/defects/{defect_id}/repair-submissions").json()
    assert [(a["attempt_no"], a["decision"]) for a in attempts] == [(1, "Rejected"), (2, None)]
    assert attempts[0]["rejection_reason"] == "Redo it"
    assert db_session.scalar(
        select(RepairSubmission.notes).where(RepairSubmission.attempt_no == 1)
    ) == "Fixed"


def test_unknown_submission_is_404(client, site):
    defect_id, _ = submitted(client, site)
    assert review(client, site, defect_id, uuid4(), "Verified", 4).status_code == 404