from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.models.defect_assignment import DefectAssignment
from app.models.membership_event import MembershipEvent
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.user import User
from app.schemas.membership import RoleChange
from app.services import membership
from app.services.defect_visibility import require_current_assignment


def headers(token):
    return {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())}


@pytest.fixture
def team(db_session, inspection):
    project, _, _, token = inspection
    user = User(email="crew@example.com", full_name="Site Crew", password_hash="unused")
    db_session.add(user)
    db_session.commit()
    return f"/projects/{project.id}/members", user, token


@pytest.mark.parametrize("role", ["contractor", "engineer"])
def test_lifecycle_and_replay(client, db_session, team, inspection, role):
    path, user, token = team
    project, actor, _, _ = inspection
    data = {"email": user.email.upper(), "role": role}
    first = headers(token)
    r = client.post(path, json=data, headers=first)
    assert r.status_code == 201
    assert r.json() == {
        "user_id": str(user.id),
        "full_name": user.full_name,
        "role": role,
        "version": 1,
        "active": True,
    }
    assert client.post(path, json=data, headers=first).json() == r.json()
    assert client.post(path, json=data, headers=headers(token)).status_code == 409
    assert (
        client.post(
            path, json={**data, "email": "different@example.com"}, headers=first
        ).status_code
        == 409
    )
    assert len(client.get(path).json()) == 2
    target = f"{path}/{user.id}"
    other = "contractor" if role == "engineer" else "engineer"
    edit = {"role": other, "expected_version": 1}
    assert (
        client.patch(target, json=edit, headers=headers(token)).json()["version"] == 2
    )
    assert client.patch(target, json=edit, headers=headers(token)).status_code == 409
    off = {"active": False, "expected_version": 2}
    assert (
        client.patch(target, json=off, headers=headers(token)).json()["active"] is False
    )
    row = db_session.get(ProjectMember, (project.id, user.id))
    assert row.removed_at and not row.active
    assert client.patch(target, json=edit, headers=headers(token)).status_code == 404
    assert client.post(path, json=data, headers=headers(token)).json()["version"] == 4
    assert not user.can_create_projects
    events = db_session.scalars(
        select(MembershipEvent).order_by(MembershipEvent.version)
    ).all()
    assert [e.action for e in events] == [
        "added",
        "role_changed",
        "deactivated",
        "reactivated",
    ]
    assert all(
        e.actor_id == actor.user_id and e.occurred_at and e.user_id == user.id
        for e in events
    )
    assert (events[1].previous_role, events[1].role) == (role, other)


def test_creator_and_self_protection(client, team, db_session, inspection):
    path, _, token = team
    _, actor, _, _ = inspection
    for change in [{"active": False}, {"role": "contractor"}]:
        assert (
            client.patch(
                f"{path}/{actor.user_id}",
                headers=headers(token),
                json={"expected_version": 1, **change},
            ).status_code
            == 409
        )
    result = client.post("/projects", json={"name": "New site"}, headers=headers(token))
    assert result.status_code == 201
    event = db_session.scalar(select(MembershipEvent))
    assert event.actor_id == event.user_id == actor.user_id
    assert event.action == "added" and event.role == "engineer"


def test_input_and_session_guards(team, client, inspection, db_session):
    path, user, token = team
    data = {"email": user.email, "role": "engineer"}
    for change in [
        {"role": "admin"},
        {"can_create_projects": True},
        {"email": "*"},
        {"actor_id": str(user.id)},
    ]:
        assert (
            client.post(
                path, json={**data, **change}, headers=headers(token)
            ).status_code
            == 422
        )
    for auth in [{"X-Request-ID": str(uuid4())}, headers("bad")]:
        assert client.post(path, json=data, headers=auth).status_code == 403
        assert (
            client.patch(
                f"{path}/{user.id}",
                json={"active": False, "expected_version": 1},
                headers=auth,
            ).status_code
            == 403
        )
    user.is_active = False
    db_session.commit()
    assert client.post(path, json=data, headers=headers(token)).status_code == 404
    project = inspection[0]
    project.status = "archived"
    db_session.commit()
    assert client.get(path).status_code == 200
    assert client.post(path, json=data, headers=headers(token)).status_code == 409
    assert db_session.scalar(select(MembershipEvent)) is None
    client.cookies.clear()
    assert client.get(path).status_code == 401
    assert client.post(path, json=data, headers=headers(token)).status_code == 401


@pytest.mark.parametrize(
    "state,code", [("contractor", 403), ("removed", 404), ("inactive", 404)]
)
def test_management_denied(team, client, inspection, db_session, state, code):
    path, user, token = team
    member = inspection[1]
    if state == "removed":
        member.removed_at = datetime.now(UTC)
    elif state == "inactive":
        member.active = False
    else:
        member.role = state
    db_session.commit()
    assert client.get(path).status_code == code
    assert (
        client.post(
            path, json={"role": "engineer", "email": user.email}, headers=headers(token)
        ).status_code
        == code
    )
    assert (
        client.patch(
            f"{path}/{member.user_id}",
            json={"role": "engineer", "expected_version": 1},
            headers=headers(token),
        ).status_code
        == code
    )
    if code == 404:
        assert client.get("/projects").json() == []


def test_project_scoped_roles(team, client, inspection, db_session):
    path, user, token = team
    member = inspection[1]
    other = Project(name="Elsewhere", created_by=user.id)
    db_session.add(other)
    db_session.commit()
    route = f"/projects/{other.id}/members"
    assert client.get(route).status_code == 404
    assert (
        client.post(
            route,
            json={"role": "engineer", "email": user.email},
            headers=headers(token),
        ).status_code
        == 404
    )
    db_session.add(
        ProjectMember(project_id=other.id, user_id=member.user_id, role="contractor")
    )
    db_session.commit()
    assert client.get(route).status_code == 403
    assert client.get(path).status_code == 200


def test_audit_failure_rolls_back(team, client, db_session, monkeypatch, inspection):
    path, user, token = team

    def fail(*args):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr(membership, "record_membership", fail)
    with pytest.raises(RuntimeError, match="audit unavailable"):
        client.post(
            path,
            json={"role": "contractor", "email": user.email},
            headers=headers(token),
        )
    assert db_session.get(ProjectMember, (inspection[0].id, user.id)) is None
    assert db_session.scalar(select(RequestReceipt)) is None


def test_open_assignment_blocks_change(
    team, inspection, client, db_session, register_draft
):
    path, user, token = team
    project = inspection[0]
    client.post(
        path, json={"email": user.email, "role": "contractor"}, headers=headers(token)
    ).raise_for_status()
    draft = register_draft(
        f"/projects/{project.id}/defects",
        {"area_id": str(inspection[2].id), "description": "Test"},
        headers(token),
    ).json()["id"]
    client.post(
        f"/defects/{draft}/approval",
        json={"expected_version": 1, "description": "Confirmed"},
        headers={**headers(token), "Idempotency-Key": str(uuid4())},
    ).raise_for_status()
    client.post(
        f"/defects/{draft}/assignment",
        json={
            "expected_version": 2,
            "contractor_id": str(user.id),
            "due_date": datetime.now(UTC).date().isoformat(),
        },
        headers={**headers(token), "Idempotency-Key": str(uuid4())},
    ).raise_for_status()
    target = f"{path}/{user.id}"
    for change in [{"active": False}, {"role": "engineer"}]:
        assert (
            client.patch(
                target, headers=headers(token), json={**change, "expected_version": 1}
            ).status_code
            == 409
        )
    db_session.execute(
        text(
            "UPDATE defect_assignments SET ended_at=clock_timestamp() WHERE defect_id=:id"
        ),
        {"id": UUID(draft)},
    )
    assert (
        client.patch(
            target,
            headers=headers(token),
            json={"active": False, "expected_version": 1},
        ).status_code
        == 200
    )


def test_contractor_scope_including_evidence(
    inspection, client, db_session, register_draft
):
    project, actor, area, token = inspection
    path = f"/projects/{project.id}/defects"
    payload = {"area_id": str(area.id), "description": "Example"}
    draft = register_draft(path, payload, headers(token)).json()["id"]
    record = f"{path}/{draft}"
    photo = client.get(record + "/photos").json()[0]["id"]
    image = f"/defects/{draft}/photos/{photo}"
    actor.role = "contractor"
    db_session.commit()
    assert client.get(record).status_code == 404
    assert client.get(image).status_code == 404
    assert register_draft(path, payload, headers(token)).status_code == 403
    assert client.get(record).status_code == 404
    assignment = DefectAssignment(
        project_id=project.id,
        defect_id=UUID(draft),
        contractor_id=actor.user_id,
        assigned_by=actor.user_id,
        due_date=datetime.now(UTC).date(),
    )
    db_session.add(assignment)
    db_session.flush()
    assert require_current_assignment(
        db_session, project.id, actor.user_id, UUID(draft), for_update=True
    ).id == UUID(draft)
    assert client.get(image).status_code == 200
    assert (
        client.patch(
            record,
            json={"description": "Edit", "expected_version": 1},
            headers=headers(token),
        ).status_code
        == 403
    )
    assert (
        client.post(
            record + "/suggestions",
            json={"photo_id": photo, "expected_version": 1},
            headers=headers(token),
        ).status_code
        == 403
    )
    assert (
        client.patch(
            record + "/suggestions/" + str(uuid4()),
            json={"decision": "rejected"},
            headers=headers(token),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/defects/{draft}/approval",
            json={"expected_version": 1, "description": "Confirm"},
            headers={**headers(token), "Idempotency-Key": str(uuid4())},
        ).status_code
        == 403
    )
    assignment.ended_at = datetime.now(UTC)
    db_session.flush()
    assert client.get(record).status_code == 404
    assert client.get(image).status_code == 404


def test_concurrent_role_changes(test_engine):
    project, actor, target = uuid4(), uuid4(), uuid4()
    with Session(test_engine) as db, db.begin():
        for uid in [actor, target]:
            db.add(
                User(
                    id=uid,
                    email=f"{uid}@example.com",
                    full_name="Member",
                    password_hash="unused",
                )
            )
        db.flush()
        db.add(Project(id=project, name="Team", created_by=actor))
        db.flush()
        for uid in [actor, target]:
            db.add(ProjectMember(project_id=project, user_id=uid, role="engineer"))
    gate = Barrier(2)

    def run():
        with Session(test_engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '5s'"))
            gate.wait(timeout=10)
            try:
                membership.change_membership(
                    db,
                    project,
                    actor,
                    uuid4(),
                    RoleChange(role="contractor", expected_version=1),
                    target,
                )
                return 200
            except HTTPException as exc:
                return exc.status_code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(lambda _: run(), range(2))) == [200, 409]
        with Session(test_engine) as db:
            assert (
                len(
                    db.scalars(
                        select(MembershipEvent).where(
                            MembershipEvent.project_id == project
                        )
                    ).all()
                )
                == 1
            )
    finally:
        with Session(test_engine) as db, db.begin():
            db.execute(delete(RequestReceipt).where(RequestReceipt.actor_id == actor))
            db.execute(
                delete(MembershipEvent).where(MembershipEvent.project_id == project)
            )
            db.execute(delete(ProjectMember).where(ProjectMember.project_id == project))
            db.execute(delete(Project).where(Project.id == project))
            db.execute(delete(User).where(User.id.in_([actor, target])))


def test_unknown_assignment_schema_blocks_contractors(
    team, client, db_session, monkeypatch
):
    from unittest.mock import Mock

    inspector = Mock()
    inspector.has_table.return_value = False
    monkeypatch.setattr(
        "app.services.defect_visibility.inspect", lambda conn: inspector
    )
    path, user, token = team
    client.post(
        path, json={"email": user.email, "role": "contractor"}, headers=headers(token)
    ).raise_for_status()
    response = client.patch(
        f"{path}/{user.id}",
        headers=headers(token),
        json={"active": False, "expected_version": 1},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Cannot verify current assignments."


def test_role_revocation_applies_to_existing_session(
    team, inspection, client, db_session, test_user
):
    path, user, token = team
    user.password_hash = db_session.get(User, inspection[1].user_id).password_hash
    db_session.commit()
    client.post(
        path, json={"email": user.email, "role": "engineer"}, headers=headers(token)
    ).raise_for_status()
    original = client.cookies.get("sitediary_session")
    login = client.post(
        "/auth/login", json={"email": user.email, "password": test_user["password"]}
    )
    login.raise_for_status()
    second = client.cookies.get("sitediary_session")
    assert client.get(path).status_code == 200
    for version, change, status in [
        (1, {"role": "contractor"}, 403),
        (2, {"active": False}, 404),
    ]:
        client.cookies.clear()
        client.cookies.set("sitediary_session", original)
        client.patch(
            f"{path}/{user.id}",
            headers=headers(token),
            json={"expected_version": version, **change},
        ).raise_for_status()
        client.cookies.clear()
        client.cookies.set("sitediary_session", second)
        assert client.get(path).status_code == status
    assert client.get("/projects").json() == []
