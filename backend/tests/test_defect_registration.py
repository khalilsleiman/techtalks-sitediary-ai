from uuid import UUID, uuid4

import pytest
from app.models.defect import Defect
from app.models.defect_status_history import DefectStatusHistory
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.site_area import SiteArea
from app.models.user import User
from app.services import defect_service
from app.services.audit import get_history, record_creation, record_transition
from app.services.workflow import DefectStatus, ProjectRole
from sqlalchemy import func, select, update


@pytest.fixture
def inspection(client, test_user, db_session):
    user_id = UUID(test_user["id"])
    project = Project(name="Block A inspection", created_by=user_id)
    db_session.add(project)
    db_session.flush()
    member = ProjectMember(project_id=project.id, user_id=user_id, role="engineer")
    area = SiteArea(project_id=project.id, building="East block")
    db_session.add_all([member, area])
    db_session.commit()
    login = client.post(
        "/auth/login",
        json={"email": test_user["email"], "password": test_user["password"]},
    )
    assert login.status_code == 200
    return project, member, area, login.headers["X-CSRF-Token"]


def headers(token):
    return {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())}


def test_register_read_edit_and_retry(client, inspection, db_session):
    project, member, area, token = inspection
    route = f"/projects/{project.id}/defects"
    new = {"area_id": str(area.id), "description": "  Crack at column C2  "}
    create_headers = headers(token)
    created = client.post(route, json=new, headers=create_headers)
    assert created.status_code == 201
    details = created.json()
    assert details["status"] == "Draft"
    assert details["version"] == 1
    assert details["description"] == "Crack at column C2"
    assert details["project_id"] == str(project.id)
    assert details["area_id"] == str(area.id)
    assert details["created_by"] == str(member.user_id)
    assert details["reference_code"].startswith("SDA-DEF-")
    assert client.post(route, json=new, headers=create_headers).json() == details
    assert db_session.scalar(select(func.count()).select_from(Defect)) == 1
    changed = {**new, "description": "Different issue"}
    assert client.post(route, json=changed, headers=create_headers).status_code == 409
    record = route + "/" + details["id"]
    assert client.get(record).json() == details
    assert client.get(route).json() == [details]

    second = client.post(route, json=changed, headers=headers(token)).json()
    assert second["reference_code"] != details["reference_code"]
    assert second["id"] != details["id"]

    other_area = SiteArea(project_id=project.id, building="West block")
    db_session.add(other_area)
    db_session.commit()
    edit = {
        "expected_version": 1,
        "description": "Crack above door",
        "area_id": str(other_area.id),
    }
    edit_headers = headers(token)
    response = client.patch(record, json=edit, headers=edit_headers)
    assert response.status_code == 200
    assert response.json()["version"] == 2
    assert response.json()["reference_code"] == details["reference_code"]
    assert response.json()["area_id"] == str(other_area.id)
    assert (
        client.patch(record, json=edit, headers=edit_headers).json() == response.json()
    )
    assert client.patch(record, json=edit, headers=headers(token)).status_code == 409
    assert client.get(record).json()["description"] == "Crack above door"

    history = get_history(db_session, UUID(details["id"]))
    assert [
        (e.sequence_no, e.previous_status, e.new_status, e.actor_id) for e in history
    ] == [(1, None, "Draft", member.user_id)]


def test_creation_rolls_back_when_history_fails(
    client, inspection, db_session, monkeypatch
):
    project, member, area, token = inspection
    route = f"/projects/{project.id}/defects"
    payload = {"area_id": str(area.id), "description": "Crack at doorway"}
    request_headers = headers(token)

    def fail_after_event(session, defect, actor_id, actor_role):
        record_creation(session, defect, actor_id, actor_role)
        raise RuntimeError("audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(defect_service, "record_creation", fail_after_event)
        with pytest.raises(RuntimeError, match="audit failure"):
            client.post(route, json=payload, headers=request_headers)

    assert db_session.scalar(select(func.count()).select_from(Defect)) == 0
    assert db_session.scalar(select(func.count()).select_from(DefectStatusHistory)) == 0
    assert (
        db_session.get(
            RequestReceipt, (member.user_id, UUID(request_headers["X-Request-ID"]))
        )
        is None
    )
    assert client.post(route, json=payload, headers=request_headers).status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"description": " "},
        {"description": None},
        {"description": "a\x00b"},
        {"description": "x" * 4001},
        {"description": "Broken slab", "status": "Approved"},
    ],
)
def test_required_fields(client, inspection, payload):
    project, _, area, token = inspection
    route = f"/projects/{project.id}/defects"
    assert (
        client.post(
            route, json={"area_id": str(area.id), **payload}, headers=headers(token)
        ).status_code
        == 422
    )
    assert (
        client.post(
            route, json={"description": "Broken slab"}, headers=headers(token)
        ).status_code
        == 422
    )
    assert client.get(route).json() == []


def test_validate_edits_and_area_scope(client, inspection, db_session):
    project, member, area, token = inspection
    route = f"/projects/{project.id}/defects"
    body = {"area_id": str(area.id), "description": "Surface damage"}
    created = client.post(route, json=body, headers=headers(token)).json()
    record = f"{route}/{created['id']}"
    for edit in (
        {},
        {"description": None},
        {"area_id": None},
        {"status": "Closed"},
        {"description": "  "},
    ):
        assert (
            client.patch(
                record, json={"expected_version": 1, **edit}, headers=headers(token)
            ).status_code
            == 422
        )
    foreign = Project(name="Other inspection", created_by=member.user_id)
    db_session.add(foreign)
    db_session.flush()
    foreign_area = SiteArea(project_id=foreign.id, building="Other project")
    inactive_area = SiteArea(
        project_id=project.id, building="Inactive area", active=False
    )
    db_session.add_all([foreign_area, inactive_area])
    db_session.commit()
    for invalid in (foreign_area.id, inactive_area.id, uuid4()):
        assert (
            client.post(
                route, json={**body, "area_id": str(invalid)}, headers=headers(token)
            ).status_code
            == 422
        )
        assert (
            client.patch(
                record,
                json={"expected_version": 1, "area_id": str(invalid)},
                headers=headers(token),
            ).status_code
            == 422
        )
    assert client.get(record).json() == created


def test_project_permissions_and_csrf(client, inspection, db_session):
    project, member, area, token = inspection
    route = f"/projects/{project.id}/defects"
    body = {"area_id": str(area.id), "description": "Surface damage"}
    registered = client.post(route, json=body, headers=headers(token)).json()
    record = route + "/" + registered["id"]
    edit = {"description": "Changed", "expected_version": 1}
    assert (
        client.post(
            route, json=body, headers={"X-Request-ID": str(uuid4())}
        ).status_code
        == 403
    )
    assert (
        client.patch(
            record, json=edit, headers={"X-Request-ID": str(uuid4())}
        ).status_code
        == 403
    )
    member.role = "contractor"
    db_session.commit()
    assert client.post(route, json=body, headers=headers(token)).status_code == 403
    assert client.patch(record, json=edit, headers=headers(token)).status_code == 403
    assert client.get(record).status_code == 403
    member.active = False
    db_session.commit()
    assert client.get(route).status_code == 404
    assert client.get(record).status_code == 404
    assert client.post(route, json=body, headers=headers(token)).status_code == 404
    assert client.patch(record, json=edit, headers=headers(token)).status_code == 404
    client.cookies.clear()
    assert client.post(route, json=body, headers=headers(token)).status_code == 401
    assert client.patch(record, json=edit, headers=headers(token)).status_code == 401
    assert client.get(record).status_code == 401


def test_teammate_can_edit_only_drafts_and_active_projects(
    client, inspection, db_session, test_user
):
    project, _, area, token = inspection
    route = f"/projects/{project.id}/defects"
    created = client.post(
        route,
        json={"area_id": str(area.id), "description": "Leaking pipe"},
        headers=headers(token),
    ).json()
    record = route + "/" + created["id"]
    owner = db_session.get(User, UUID(test_user["id"]))
    teammate = User(
        email="other.engineer@example.com",
        full_name="Second engineer",
        password_hash=owner.password_hash,
    )
    db_session.add(teammate)
    db_session.flush()
    db_session.add(
        ProjectMember(project_id=project.id, user_id=teammate.id, role="engineer")
    )
    db_session.commit()
    client.cookies.clear()
    auth = client.post(
        "/auth/login", json={"email": teammate.email, "password": test_user["password"]}
    )
    token = auth.headers["X-CSRF-Token"]
    edit = {"expected_version": 1, "description": "Leaking pipe fitting"}
    assert client.patch(record, json=edit, headers=headers(token)).status_code == 200
    stored = db_session.get(Defect, UUID(created["id"]))
    record_transition(
        db_session, stored, DefectStatus.APPROVED, teammate.id, ProjectRole.ENGINEER
    )
    db_session.commit()
    assert [
        (e.previous_status, e.new_status, e.actor_id)
        for e in get_history(db_session, stored.id)
    ] == [
        (None, "Draft", owner.id),
        ("Draft", "Approved", teammate.id),
    ]
    edit["expected_version"] = 3
    assert client.patch(record, json=edit, headers=headers(token)).status_code == 409
    assert client.get(record).json()["status"] == "Approved"
    other = client.post(
        route,
        json={"area_id": str(area.id), "description": "Another draft"},
        headers=headers(token),
    ).json()
    record = route + "/" + other["id"]
    edit["expected_version"] = 1
    project.status = "archived"
    db_session.commit()
    assert client.patch(record, json=edit, headers=headers(token)).status_code == 409
    assert (
        client.post(
            route,
            json={"area_id": str(area.id), "description": "New"},
            headers=headers(token),
        ).status_code
        == 409
    )
    assert client.get(record).json()["version"] == 1


def test_edit_checks_locked_row_even_when_draft_is_cached(
    client, inspection, db_session
):
    project, _, area, token = inspection
    route = f"/projects/{project.id}/defects"
    created = client.post(
        route,
        json={"area_id": str(area.id), "description": "Original"},
        headers=headers(token),
    ).json()
    draft = db_session.get(Defect, UUID(created["id"]))

    # Simulate an intervening write without refreshing the ORM identity map.
    db_session.execute(
        update(Defect)
        .where(Defect.id == draft.id)
        .values(description="Newer edit", version=2)
        .execution_options(synchronize_session=False)
    )
    assert draft.version == 1
    response = client.patch(
        f"{route}/{draft.id}",
        json={"expected_version": 1, "description": "Stale edit"},
        headers=headers(token),
    )
    assert response.status_code == 409
    db_session.refresh(draft)
    assert (draft.version, draft.description) == (2, "Newer edit")


def test_defect_cannot_be_accessed_through_another_project(
    client, inspection, db_session
):
    project, member, area, token = inspection
    route = f"/projects/{project.id}/defects"
    created = client.post(
        route,
        json={"area_id": str(area.id), "description": "Leaking pipe"},
        headers=headers(token),
    ).json()
    other = Project(name="Other site", created_by=member.user_id)
    db_session.add(other)
    db_session.flush()
    db_session.add(
        ProjectMember(project_id=other.id, user_id=member.user_id, role="engineer")
    )
    db_session.commit()

    other_route = f"/projects/{other.id}/defects"
    assert client.get(other_route).json() == []
    record = f"{other_route}/{created['id']}"
    assert client.get(record).status_code == 404
    response = client.patch(
        record,
        json={"expected_version": 1, "description": "Wrong project"},
        headers=headers(token),
    )
    assert response.status_code == 404
    assert client.get(f"{route}/{created['id']}").json() == created
