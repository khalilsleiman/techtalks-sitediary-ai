"""SDA-14 acceptance criteria: engineers assign approved defects to contractors."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.user import User
from app.services.audit import get_history


def add_member(db, project_id, email, role, password_hash):
    user = User(email=email, full_name=email.split("@")[0], password_hash=password_hash)
    db.add(user)
    db.flush()
    db.add(ProjectMember(project_id=project_id, user_id=user.id, role=role))
    db.commit()
    return user


def login(client, email, password):
    client.cookies.clear()
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.headers["X-CSRF-Token"]


def headers(token, key=None):
    return {"X-CSRF-Token": token, "Idempotency-Key": str(key or uuid4())}


def due(days=7):
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


def assign(client, defect_id, token, contractor_id, *, version=2, key=None, **fields):
    body = {
        "contractor_id": str(contractor_id),
        "due_date": due(),
        "expected_version": version,
        **fields,
    }
    return client.post(
        f"/defects/{defect_id}/assignment", json=body, headers=headers(token, key)
    )


@pytest.fixture
def team(inspection, db_session, test_user):
    project, member, _, _ = inspection
    password_hash = db_session.get(User, member.user_id).password_hash
    contractor1 = add_member(
        db_session, project.id, "contractor1@example.com", "contractor", password_hash
    )
    contractor2 = add_member(
        db_session, project.id, "contractor2@example.com", "contractor", password_hash
    )
    engineer2 = add_member(
        db_session, project.id, "engineer2@example.com", "engineer", password_hash
    )
    other = Project(name="Other project", created_by=member.user_id)
    db_session.add(other)
    db_session.flush()
    outsider = add_member(
        db_session, other.id, "outsider@example.com", "contractor", password_hash
    )
    return {
        "contractor1": contractor1,
        "contractor2": contractor2,
        "engineer2": engineer2,
        "outsider": outsider,
        "password": test_user["password"],
    }


@pytest.fixture
def draft(inspection, register_draft):
    project, _, area, token = inspection
    response = register_draft(
        f"/projects/{project.id}/defects",
        {"area_id": str(area.id), "description": "Hairline crack"},
        {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


@pytest.fixture
def approved(client, inspection, draft):
    _, _, _, token = inspection
    response = client.post(
        f"/defects/{draft}/approval",
        headers=headers(token),
        json={"expected_version": 1, "description": "Confirmed crack"},
    )
    assert response.status_code == 200, response.text
    return draft


def test_engineer_assigns_approved_defect(
    client, inspection, team, approved, db_session, test_user
):
    project, member, _, token = inspection
    contractor = team["contractor1"]

    response = assign(client, approved, token, contractor.id)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert (data["status"], data["kind"], data["version"]) == ("Assigned", "initial", 3)
    assert data["assigned_by"] == str(member.user_id)
    assert data["previous_assignment_id"] is None

    # Audit: record_transition wrote one event with actor and timestamp.
    history = get_history(db_session, approved)
    assert [(e.previous_status, e.new_status) for e in history] == [
        (None, "Draft"),
        ("Draft", "Approved"),
        ("Approved", "Assigned"),
    ]
    assert history[-1].actor_id == member.user_id
    assert history[-1].changed_at.utcoffset() is not None

    current = db_session.scalar(
        select(DefectAssignment).where(
            DefectAssignment.defect_id == approved, DefectAssignment.ended_at.is_(None)
        )
    )
    assert (current.contractor_id, current.assigned_by) == (
        contractor.id,
        member.user_id,
    )

    # The assigned contractor can now view the defect and its inspection photos.
    login(client, contractor.email, team["password"])
    record = f"/projects/{project.id}/defects/{approved}"
    assert client.get(record).status_code == 200
    assert client.get(record + "/photos").json()
    assert [d["id"] for d in client.get(f"/projects/{project.id}/defects").json()] == [
        str(approved)
    ]


def test_any_project_engineer_can_assign(client, team, approved):
    token = login(client, team["engineer2"].email, team["password"])
    assert assign(client, approved, token, team["contractor1"].id).status_code == 200


def test_retry_returns_saved_result_without_duplicates(
    client, inspection, team, approved, db_session
):
    _, _, _, token = inspection
    key = uuid4()
    first = assign(client, approved, token, team["contractor1"].id, key=key)
    again = assign(client, approved, token, team["contractor1"].id, key=key)
    changed = assign(client, approved, token, team["contractor2"].id, key=key)

    assert first.status_code == again.status_code == 200
    assert again.json() == first.json()
    assert changed.status_code == 409
    rows = db_session.scalars(
        select(DefectAssignment).where(DefectAssignment.defect_id == approved)
    ).all()
    assert len(rows) == 1
    assert len(get_history(db_session, approved)) == 3


def test_only_approved_defects_get_a_first_assignment(
    client, inspection, team, draft, db_session
):
    _, member, _, token = inspection
    key = uuid4()
    response = assign(client, draft, token, team["contractor1"].id, version=1, key=key)

    assert response.status_code == 409
    defect = db_session.get(Defect, draft)
    assert (defect.status, defect.version) == ("Draft", 1)
    assert [e.new_status for e in get_history(db_session, draft)] == ["Draft"]
    assert db_session.get(RequestReceipt, (member.user_id, key)) is None


def test_stale_version_is_rejected(client, inspection, team, approved):
    _, _, _, token = inspection
    assert (
        assign(client, approved, token, team["contractor1"].id, version=1).status_code
        == 409
    )


@pytest.mark.parametrize("who", ["outsider", "engineer2"])
def test_assignee_must_be_contractor_of_the_project(
    client, inspection, team, approved, db_session, who
):
    _, _, _, token = inspection
    response = assign(client, approved, token, team[who].id)
    assert response.status_code == 422
    assert db_session.get(Defect, approved).status == "Approved"


def test_inactive_contractor_is_rejected(
    client, inspection, team, approved, db_session
):
    project, _, _, token = inspection
    membership = db_session.get(ProjectMember, (project.id, team["contractor2"].id))
    membership.active = False
    db_session.commit()
    assert assign(client, approved, token, team["contractor2"].id).status_code == 422


def test_invalid_input_is_rejected(client, inspection, team, approved, db_session):
    _, _, _, token = inspection
    contractor = team["contractor1"].id
    assert (
        assign(client, approved, token, contractor, due_date=due(-1)).status_code == 422
    )
    assert (
        assign(client, approved, token, contractor, status="Closed").status_code == 422
    )
    assert assign(client, approved, token, contractor, version=0).status_code == 422
    missing = client.post(
        f"/defects/{approved}/assignment",
        json={"contractor_id": str(contractor), "expected_version": 2},
        headers=headers(token),
    )
    assert missing.status_code == 422
    assert db_session.get(Defect, approved).status == "Approved"


def test_contractors_cannot_assign(client, inspection, team, approved):
    _, _, _, token = inspection
    assert assign(client, approved, token, team["contractor1"].id).status_code == 200

    # The assigned contractor can see the defect, so they are told 403.
    token1 = login(client, team["contractor1"].email, team["password"])
    response = assign(client, approved, token1, team["contractor2"].id, version=3)
    assert response.status_code == 403

    # Another contractor cannot even see it, including assigning it to themselves.
    token2 = login(client, team["contractor2"].email, team["password"])
    assert (
        assign(client, approved, token2, team["contractor2"].id, version=3).status_code
        == 404
    )


def test_access_rules(client, inspection, team, approved, db_session):
    project, _, _, token = inspection
    contractor = team["contractor1"].id
    no_csrf = client.post(
        f"/defects/{approved}/assignment",
        json={
            "contractor_id": str(contractor),
            "due_date": due(),
            "expected_version": 2,
        },
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert no_csrf.status_code == 403
    assert assign(client, uuid4(), token, contractor).status_code == 404

    project.status = "archived"
    db_session.commit()
    assert assign(client, approved, token, contractor).status_code == 409

    outsider_token = login(client, team["outsider"].email, team["password"])
    assert assign(client, approved, outsider_token, contractor).status_code == 404


def test_reassignment_hands_over_without_status_event(
    client, inspection, team, approved, db_session
):
    project, _, _, token = inspection
    assert assign(client, approved, token, team["contractor1"].id).status_code == 200

    response = assign(client, approved, token, team["contractor2"].id, version=3)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert (data["kind"], data["status"], data["version"]) == (
        "reassignment",
        "Assigned",
        4,
    )
    assert len(get_history(db_session, approved)) == 3  # no new status event

    old, new = db_session.scalars(
        select(DefectAssignment)
        .where(DefectAssignment.defect_id == approved)
        .order_by(DefectAssignment.assigned_at, DefectAssignment.ended_at.desc())
    ).all()
    assert old.contractor_id == team["contractor1"].id
    assert new.contractor_id == team["contractor2"].id
    assert old.ended_at is not None and new.ended_at is None
    assert data["previous_assignment_id"] == str(old.id)

    record = f"/projects/{project.id}/defects/{approved}"
    login(client, team["contractor1"].email, team["password"])
    assert client.get(record).status_code == 404  # former contractor loses access
    login(client, team["contractor2"].email, team["password"])
    assert client.get(record).status_code == 200


def test_engineer_lists_project_contractors(client, inspection, team):
    project, _, _, _ = inspection
    response = client.get(f"/projects/{project.id}/contractors")
    assert response.status_code == 200
    assert [c["email"] for c in response.json()] == [
        "contractor1@example.com",
        "contractor2@example.com",
    ]

    login(client, team["contractor1"].email, team["password"])
    assert client.get(f"/projects/{project.id}/contractors").status_code == 403


def test_current_assignment_follows_handover(
    client, inspection, team, approved, test_user
):
    project, _, _, token = inspection
    first, second = team["contractor1"], team["contractor2"]
    path = f"/projects/{project.id}/defects/{approved}/assignment"
    assert client.get(path).status_code == 404
    result = assign(client, approved, token, first.id, due_date=due(0))
    assert result.status_code == 200
    current = client.get(path)
    assert current.status_code == 200
    assert current.headers["cache-control"] == "no-store"
    assert current.json() == {
        "contractor_name": first.full_name,
        "due_date": result.json()["data"]["due_date"],
        "assigned_at": result.json()["data"]["assigned_at"],
    }
    login(client, first.email, team["password"])
    assert client.get(path).json() == current.json()
    login(client, second.email, team["password"])
    assert client.get(path).status_code == 404
    token = login(client, test_user["email"], test_user["password"])
    handover = assign(client, approved, token, second.id, version=3, due_date=due(14))
    assert handover.status_code == 200
    updated = client.get(path).json()
    assert updated["contractor_name"] == second.full_name
    assert updated["due_date"] == handover.json()["data"]["due_date"]
    login(client, first.email, team["password"])
    assert client.get(path).status_code == 404
    login(client, second.email, team["password"])
    assert client.get(path).json() == updated


def test_assignment_read_requires_project_access(
    client, inspection, team, approved, db_session
):
    project, _, _, token = inspection
    contractor = team["contractor1"]
    assert assign(client, approved, token, contractor.id).status_code == 200
    path = f"/projects/{project.id}/defects/{approved}/assignment"
    other = db_session.scalar(select(Project).where(Project.id != project.id))
    assert (
        client.get(f"/projects/{other.id}/defects/{approved}/assignment").status_code
        == 404
    )
    login(client, team["outsider"].email, team["password"])
    assert client.get(path).status_code == 404
    login(client, contractor.email, team["password"])
    member = db_session.get(ProjectMember, (project.id, contractor.id))
    member.removed_at = datetime.now(UTC)
    db_session.commit()
    assert client.get(path).status_code == 404
    client.cookies.clear()
    assert client.get(path).status_code == 401
