"""Story 1 acceptance criteria - assigning approved defects."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.models import DefectAssignment, DefectStatusHistory, ProjectMember
from tests.helpers import write_headers


def _body(contractor_id: uuid.UUID, version: int = 2, days: int = 7) -> dict[str, object]:
    return {
        "contractor_id": str(contractor_id),
        "due_date": (date.today() + timedelta(days=days)).isoformat(),
        "expected_version": version,
    }


def test_engineer_assigns_approved_defect(client_for, seed, make_defect, db):
    defect = make_defect("Approved")
    contractor = seed.users["contractor1"]

    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment", json=_body(contractor.id), headers=write_headers()
    )

    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["status"] == "Assigned"
    assert data["kind"] == "initial"
    assert data["version"] == 3
    assert data["assigned_by"] == str(seed.users["engineer1"].id)

    # Audit: one new status event with actor, previous/new status and timestamp.
    events = db.execute(
        select(DefectStatusHistory)
        .where(DefectStatusHistory.defect_id == defect.id)
        .order_by(DefectStatusHistory.sequence_no)
    ).scalars().all()
    assert [e.new_status for e in events] == ["Draft", "Approved", "Assigned"]
    assert events[-1].previous_status == "Approved"
    assert events[-1].actor_id == seed.users["engineer1"].id
    assert events[-1].changed_at is not None

    # The contractor is recorded on the open assignment (the dashboard in SDA-15 reads this).
    current = db.execute(
        select(DefectAssignment).where(
            DefectAssignment.defect_id == defect.id, DefectAssignment.ended_at.is_(None)
        )
    ).scalar_one()
    assert current.contractor_id == contractor.id


def test_any_project_engineer_can_assign(client_for, seed, make_defect):
    defect = make_defect("Approved")  # created by engineer1
    res = client_for("engineer2").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor1"].id), headers=write_headers()
    )
    assert res.status_code == 200, res.text


def test_draft_defect_cannot_be_assigned(client_for, seed, make_defect, db):
    defect = make_defect("Draft")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment",
        json=_body(seed.users["contractor1"].id, version=1),
        headers=write_headers(),
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "INVALID_STATE"
    db.refresh(defect)
    assert defect.status == "Draft"
    assert defect.version == 1


def test_closed_defect_cannot_be_reassigned(client_for, seed, make_defect):
    defect = make_defect("Closed", contractor="contractor1")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor2"].id), headers=write_headers()
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "INVALID_STATE"


def test_assigned_contractor_cannot_assign(client_for, seed, make_defect):
    defect = make_defect("Assigned", contractor="contractor1")
    res = client_for("contractor1").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor2"].id), headers=write_headers()
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN"


def test_contractor_cannot_assign_to_themselves(client_for, seed, make_defect, db):
    defect = make_defect("Approved")
    res = client_for("contractor1").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor1"].id), headers=write_headers()
    )
    # They cannot see an unassigned defect, so it looks missing.
    assert res.status_code == 404
    db.refresh(defect)
    assert defect.status == "Approved"


def test_engineer_from_other_project_gets_404(client_for, seed, make_defect):
    defect = make_defect("Approved")
    res = client_for("engineer_b").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor1"].id), headers=write_headers()
    )
    assert res.status_code == 404


def test_contractor_from_other_project_is_rejected(client_for, seed, make_defect):
    defect = make_defect("Approved")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor_b"].id), headers=write_headers()
    )
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "contractor_id"


def test_engineer_cannot_be_the_assignee(client_for, seed, make_defect):
    defect = make_defect("Approved")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["engineer2"].id), headers=write_headers()
    )
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "contractor_id"


def test_inactive_contractor_is_rejected(client_for, seed, make_defect, db):
    membership = db.get(ProjectMember, (seed.project_a.id, seed.users["contractor2"].id))
    membership.active = False
    db.commit()
    defect = make_defect("Approved")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor2"].id), headers=write_headers()
    )
    assert res.status_code == 422


def test_past_due_date_is_rejected(client_for, seed, make_defect):
    defect = make_defect("Approved")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment",
        json=_body(seed.users["contractor1"].id, days=-1),
        headers=write_headers(),
    )
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "due_date"


def test_missing_due_date_is_rejected(client_for, seed, make_defect):
    defect = make_defect("Approved")
    body = _body(seed.users["contractor1"].id)
    del body["due_date"]
    res = client_for("engineer1").post(f"/defects/{defect.id}/assignment", json=body, headers=write_headers())
    assert res.status_code == 422
    assert res.json()["error"]["field"] == "due_date"


def test_stale_version_is_rejected(client_for, seed, make_defect):
    defect = make_defect("Approved")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment",
        json=_body(seed.users["contractor1"].id, version=1),
        headers=write_headers(),
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "VERSION_CONFLICT"


def test_missing_idempotency_key_is_bad_request(client_for, seed, make_defect):
    defect = make_defect("Approved")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment",
        json=_body(seed.users["contractor1"].id),
        headers={"X-CSRF-Token": write_headers()["X-CSRF-Token"]},
    )
    assert res.status_code == 400


def test_missing_csrf_token_is_forbidden(client_for, seed, make_defect):
    defect = make_defect("Approved")
    res = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment",
        json=_body(seed.users["contractor1"].id),
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert res.status_code == 403


def test_signed_out_user_gets_401(db, seed, make_defect):
    from app.main import app
    from fastapi.testclient import TestClient

    defect = make_defect("Approved")
    res = TestClient(app).post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor1"].id), headers=write_headers()
    )
    assert res.status_code == 401


def test_retry_with_same_key_creates_no_duplicates(client_for, seed, make_defect, db):
    defect = make_defect("Approved")
    key = uuid.uuid4()
    client = client_for("engineer1")
    body = _body(seed.users["contractor1"].id)

    first = client.post(f"/defects/{defect.id}/assignment", json=body, headers=write_headers(key))
    second = client.post(f"/defects/{defect.id}/assignment", json=body, headers=write_headers(key))

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assignments = db.execute(
        select(DefectAssignment).where(DefectAssignment.defect_id == defect.id)
    ).scalars().all()
    events = db.execute(
        select(DefectStatusHistory).where(DefectStatusHistory.defect_id == defect.id)
    ).scalars().all()
    assert len(assignments) == 1
    assert len(events) == 3


def test_reused_key_with_different_body_conflicts(client_for, seed, make_defect):
    defect = make_defect("Approved")
    key = uuid.uuid4()
    client = client_for("engineer1")
    client.post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor1"].id), headers=write_headers(key)
    )
    res = client.post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor2"].id), headers=write_headers(key)
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_second_engineer_with_old_version_gets_conflict(client_for, seed, make_defect):
    defect = make_defect("Approved")
    first = client_for("engineer1").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor1"].id), headers=write_headers()
    )
    second = client_for("engineer2").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor2"].id), headers=write_headers()
    )
    assert first.status_code == 200
    assert second.status_code == 409


def test_reassignment_moves_access_and_keeps_history(client_for, seed, make_defect, db):
    defect = make_defect("Assigned", contractor="contractor1")
    res = client_for("engineer2").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor2"].id), headers=write_headers()
    )
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["kind"] == "reassignment"
    assert data["status"] == "Assigned"
    assert data["previous_assignment_id"] is not None

    # Old assignment is closed (handover time), new one is open.
    rows = db.execute(
        select(DefectAssignment).where(DefectAssignment.defect_id == defect.id).order_by(DefectAssignment.assigned_at)
    ).scalars().all()
    assert len(rows) == 2
    assert rows[0].contractor_id == seed.users["contractor1"].id and rows[0].ended_at is not None
    assert rows[1].contractor_id == seed.users["contractor2"].id and rows[1].ended_at is None
    assert rows[1].assigned_by == seed.users["engineer2"].id

    # Reassignment adds no status event.
    events = db.execute(
        select(DefectStatusHistory).where(DefectStatusHistory.defect_id == defect.id)
    ).scalars().all()
    assert len(events) == 2

    # Former contractor can no longer act on it: they get 404 instead of 403.
    res = client_for("contractor1").post(
        f"/defects/{defect.id}/assignment", json=_body(seed.users["contractor1"].id, version=3), headers=write_headers()
    )
    assert res.status_code == 404


def test_engineer_lists_project_contractors(client_for, seed):
    res = client_for("engineer1").get(f"/projects/{seed.project_a.id}/contractors")
    assert res.status_code == 200
    names = [c["full_name"] for c in res.json()["data"]]
    assert names == ["contractor1", "contractor2"]


def test_contractor_cannot_list_contractors(client_for, seed):
    res = client_for("contractor1").get(f"/projects/{seed.project_a.id}/contractors")
    assert res.status_code == 403
