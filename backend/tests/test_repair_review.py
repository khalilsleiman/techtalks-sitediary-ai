"""SDA-17 acceptance criteria: engineers reject or verify repairs."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.defect import Defect
from app.models.defect_status_history import DefectStatusHistory
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.repair_submission import RepairSubmission
from app.models.request_receipt import RequestReceipt
from app.models.user import User
from app.schemas.assignment import AssignmentRequest
from app.schemas.repair import RepairReviewRequest
from app.services.audit import get_history
from app.services.defect_assignment import assign_defect
from app.services.inspection_images import InspectionImage
from app.services.repair_review import review_repair
from app.services.repair_submission import submit_repair
from tests.test_defect_assignment import due
from tests.test_repair_submission import assigned, png, submit

pytest_plugins = ["tests.test_approval_concurrency", "tests.test_contractor_dashboard"]


def submitted(client, site):
    """A defect with one pending repair; the engineer session is active."""
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    data = submit(client, site, defect_id, 3, notes="Fixed").json()["data"]
    site["as_engineer"]()
    return defect_id, data["submission_id"]


def review(
    client, site, defect_id, submission_id, decision, version, reason=None, *, key=None
):
    body = {"decision": decision, "expected_version": version}
    if reason is not None:
        body["rejection_reason"] = reason
    return client.put(
        f"/defects/{defect_id}/repair-submissions/{submission_id}/review",
        json=body,
        headers={
            "X-CSRF-Token": site["csrf"](),
            "Idempotency-Key": str(key or uuid4()),
        },
    )


def last_event(db_session, defect_id):
    return db_session.scalars(
        select(DefectStatusHistory)
        .where(DefectStatusHistory.defect_id == defect_id)
        .order_by(DefectStatusHistory.sequence_no.desc())
    ).first()


def test_engineer_rejects_with_reason(client, site, db_session):
    defect_id, submission_id = submitted(client, site)
    response = review(
        client, site, defect_id, submission_id, "Rejected", 4, "Crack still visible"
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert (data["status"], data["decision"], data["version"]) == (
        "Rejected",
        "Rejected",
        5,
    )
    assert data["rejection_reason"] == "Crack still visible"

    event = last_event(db_session, defect_id)
    assert (event.previous_status, event.new_status) == ("Repair submitted", "Rejected")
    assert str(event.submission_id) == submission_id
    assert str(event.actor_id) == data["reviewed_by"]


def test_rejection_needs_a_reason(client, site):
    defect_id, submission_id = submitted(client, site)
    assert (
        review(client, site, defect_id, submission_id, "Rejected", 4).status_code == 422
    )
    assert (
        review(client, site, defect_id, submission_id, "Rejected", 4, "   ").status_code
        == 422
    )


def test_engineer_verifies_and_closes(client, site, db_session):
    defect_id, submission_id = submitted(client, site)
    response = review(client, site, defect_id, submission_id, "Verified", 4)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert (data["status"], data["decision"], data["rejection_reason"]) == (
        "Closed",
        "Verified",
        None,
    )
    assert last_event(db_session, defect_id).new_status == "Closed"


def test_verification_takes_no_reason(client, site):
    defect_id, submission_id = submitted(client, site)
    assert (
        review(client, site, defect_id, submission_id, "Verified", 4, "ok").status_code
        == 422
    )


def test_contractor_cannot_review(client, site):
    defect_id, submission_id = submitted(client, site)
    site["view_as"]("contractor1")
    for decision, reason in (("Verified", None), ("Rejected", "no")):
        assert (
            review(
                client, site, defect_id, submission_id, decision, 4, reason
            ).status_code
            == 403
        )


def test_decision_is_final(client, site):
    defect_id, submission_id = submitted(client, site)
    assert (
        review(client, site, defect_id, submission_id, "Verified", 4).status_code == 200
    )
    assert (
        review(
            client, site, defect_id, submission_id, "Rejected", 5, "late"
        ).status_code
        == 409
    )


def test_stale_version_is_rejected(client, site):
    defect_id, submission_id = submitted(client, site)
    assert (
        review(client, site, defect_id, submission_id, "Verified", 3).status_code == 409
    )


def test_rejected_defect_accepts_new_attempt_and_keeps_old(client, site, db_session):
    defect_id, first_id = submitted(client, site)
    assert (
        review(client, site, defect_id, first_id, "Rejected", 4, "Redo it").status_code
        == 200
    )

    site["view_as"]("contractor1")
    second = submit(client, site, defect_id, 5, notes="Second try")
    assert second.status_code == 201, second.text
    assert second.json()["data"]["attempt_no"] == 2

    attempts = client.get(f"/defects/{defect_id}/repair-submissions").json()
    assert [(a["attempt_no"], a["decision"]) for a in attempts] == [
        (1, "Rejected"),
        (2, None),
    ]
    assert attempts[0]["rejection_reason"] == "Redo it"
    assert (
        db_session.scalar(
            select(RepairSubmission.notes).where(RepairSubmission.id == UUID(first_id))
        )
        == "Fixed"
    )


def test_unknown_submission_is_404(client, site):
    defect_id, _ = submitted(client, site)
    assert review(client, site, defect_id, uuid4(), "Verified", 4).status_code == 404


@pytest.mark.parametrize(
    "decision,reason,status",
    [("Verified", None, "Closed"), ("Rejected", "  Seal the gap  ", "Rejected")],
)
def test_review_receipt_and_history(
    client, site, db_session, test_user, decision, reason, status
):
    defect_id, submission_id = submitted(client, site)
    key = uuid4()
    args = (client, site, defect_id, submission_id)
    result = review(*args, decision, 4, reason, key=key)
    assert result.status_code == 200
    again = review(*args, decision, 4, reason, key=key)
    assert again.status_code == 200
    assert again.json() == result.json()
    for changed in [
        ("Rejected", 4, "Different reason"),
        (decision, 5, reason),
        ("Verified", 4, None) if reason else ("Rejected", 4, "Redo"),
    ]:
        conflict = review(*args, *changed, key=key)
        assert conflict.status_code == 409
        assert "different input" in conflict.json()["detail"]
    history = client.get(f"/defects/{defect_id}/history").json()
    assert len(history) == 5
    event = history[-1]
    assert event["submission_id"] == submission_id
    assert (
        event["new_status"] == status and event["previous_status"] == "Repair submitted"
    )
    assert event["actor_id"] == test_user["id"] == result.json()["data"]["reviewed_by"]
    assert event["changed_at"] and result.json()["data"]["reviewed_at"]
    assert event["rejection_reason"] == ("Seal the gap" if reason else None)
    assert history[-2]["rejection_reason"] is None
    assert db_session.get(Defect, defect_id).version == 5


@pytest.mark.parametrize(
    "case,status",
    [("archived", 409), ("inactive", 404), ("unrelated", 404), ("self", 403)],
)
def test_review_permissions(client, site, db_session, test_user, case, status):
    defect_id, submission_id = submitted(client, site)
    project = site["project"]
    actor = UUID(test_user["id"])
    if case == "archived":
        project.status = "archived"
    elif case == "inactive":
        db_session.get(ProjectMember, (project.id, actor)).active = False
    elif case == "unrelated":
        actor = site["people"]["contractor2"].id
        other = Project(name="Other site", created_by=actor)
        db_session.add(other)
        db_session.flush()
        # This engineer belongs only to the other project.
        db_session.delete(db_session.get(ProjectMember, (project.id, actor)))
        db_session.add(
            ProjectMember(project_id=other.id, user_id=actor, role="engineer")
        )
        site["view_as"]("contractor2")
    else:
        # Simulate a role change after submission to exercise the independent reviewer check.
        actor = site["people"]["contractor1"].id
        db_session.get(ProjectMember, (project.id, actor)).role = "engineer"
        site["view_as"]("contractor1")
    db_session.commit()
    for decision, reason in [("Rejected", "Redo"), ("Verified", None)]:
        key = uuid4()
        response = review(
            client, site, defect_id, submission_id, decision, 4, reason, key=key
        )
        assert response.status_code == status, response.text
        if case == "self":
            assert "you submitted" in response.json()["detail"]
        assert db_session.get(RequestReceipt, (actor, key)) is None
    assert db_session.get(RepairSubmission, UUID(submission_id)).decision is None
    assert len(get_history(db_session, defect_id)) == 4
    assert db_session.get(Defect, defect_id).version == 4


def test_invalid_reason_cannot_record_a_decision(client, site):
    defect_id, submission_id = submitted(client, site)
    for reason in ["x" * 2001, "bad\x00text"]:
        assert (
            review(
                client, site, defect_id, submission_id, "Rejected", 4, reason
            ).status_code
            == 422
        )
    assert (
        review(client, site, defect_id, submission_id, "Verified", 4).status_code == 200
    )


def test_pending_review_requires_repair_submitted_status(client, site, db_session):
    defect_id, submission_id = submitted(client, site)
    defect = db_session.get(Defect, defect_id)
    defect.status = "Assigned"
    db_session.commit()

    result = review(client, site, defect_id, submission_id, "Verified", 4)
    assert result.status_code == 409
    assert db_session.get(RepairSubmission, UUID(submission_id)).decision is None
    assert len(get_history(db_session, defect_id)) == 4


def test_competing_engineers_decide_once(test_engine, committed_draft, bucket):
    defect_id, actors = committed_draft
    engineers = actors.copy()
    crew = uuid4()
    actors.append(crew)  # Include the contractor in committed_draft teardown.
    with Session(test_engine) as db:
        defect = db.get(Defect, defect_id)
        db.add(
            User(
                id=crew,
                email=f"{crew}@example.com",
                full_name="Crew",
                password_hash="unused",
            )
        )
        db.flush()
        db.add(
            ProjectMember(project_id=defect.project_id, user_id=crew, role="contractor")
        )
        defect.status, defect.version = "Approved", 2
        db.commit()
        assign_defect(
            db,
            defect_id,
            engineers[0],
            uuid4(),
            AssignmentRequest(expected_version=2, contractor_id=crew, due_date=due()),
        )
        attempt = submit_repair(
            db,
            defect_id,
            crew,
            uuid4(),
            3,
            None,
            [InspectionImage(BytesIO(png()), "image/png", "test")],
        ).data
    gate = Barrier(2)

    def decide(index):
        with Session(test_engine) as db:
            db.execute(text("SET LOCAL statement_timeout = '10s'"))
            cached = db.get(RepairSubmission, attempt.submission_id)
            assert cached.decision is None
            data = RepairReviewRequest(
                decision="Verified" if index else "Rejected",
                expected_version=4,
                rejection_reason=None if index else "Seal it",
            )
            gate.wait(timeout=10)
            try:
                return review_repair(
                    db,
                    defect_id,
                    attempt.submission_id,
                    engineers[index],
                    uuid4(),
                    data,
                ).data
            except HTTPException as exc:
                assert exc.status_code == 409
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(decide, [0, 1]))
    assert results.count(None) == 1
    winner = results[0] or results[1]
    with Session(test_engine) as db:
        saved = db.get(RepairSubmission, attempt.submission_id)
        assert (saved.reviewed_by, saved.decision, saved.rejection_reason) == (
            winner.reviewed_by,
            winner.decision,
            winner.rejection_reason,
        )
        defect = db.get(Defect, defect_id)
        assert (defect.version, defect.status) == (5, winner.status)
        events = [
            e
            for e in get_history(db, defect_id)
            if e.previous_status == "Repair submitted"
        ]
        assert [(e.actor_id, e.submission_id, e.new_status) for e in events] == [
            (winner.reviewed_by, saved.id, winner.status)
        ]
