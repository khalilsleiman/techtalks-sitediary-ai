from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.site_area import SiteArea

AREA_PAYLOAD = {
    "building": "Building A",
    "floor": "Floor 2",
    "room": "Room 204",
    "grid_line": "B-3",
}


@pytest.fixture
def authenticated_headers(client, test_user):
    response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert response.status_code == 200

    return {
        "X-CSRF-Token": response.headers["X-CSRF-Token"],
        "X-Request-ID": str(uuid4()),
    }


@pytest.fixture
def project_id(client, authenticated_headers):
    response = client.post(
        "/projects",
        json={"name": "Site Area Test Project"},
        headers=authenticated_headers,
    )

    assert response.status_code == 201

    authenticated_headers["X-Request-ID"] = str(uuid4())

    return response.json()["project"]["id"]


def test_create_site_area_success(
    client,
    authenticated_headers,
    project_id,
    db_session,
):
    response = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 201

    area = response.json()

    assert area["project_id"] == project_id
    assert area["building"] == "Building A"
    assert area["floor"] == "Floor 2"
    assert area["room"] == "Room 204"
    assert area["grid_line"] == "B-3"
    assert area["active"] is True

    stored_area = db_session.get(
        SiteArea,
        UUID(area["id"]),
    )

    assert stored_area is not None
    assert stored_area.project_id == UUID(project_id)


def test_create_site_area_optional_fields(
    client,
    authenticated_headers,
    project_id,
):
    response = client.post(
        f"/projects/{project_id}/areas",
        json={"building": "Building B"},
        headers=authenticated_headers,
    )

    assert response.status_code == 201

    area = response.json()

    assert area["building"] == "Building B"
    assert area["floor"] is None
    assert area["room"] is None
    assert area["grid_line"] is None


def test_list_site_areas_empty(client, project_id):
    response = client.get(f"/projects/{project_id}/areas")

    assert response.status_code == 200
    assert response.json() == []


def test_list_created_site_area(
    client,
    authenticated_headers,
    project_id,
):
    created = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert created.status_code == 201

    response = client.get(f"/projects/{project_id}/areas")

    assert response.status_code == 200
    assert response.json() == [created.json()]


def test_list_site_areas_requires_authentication(client):
    response = client.get(f"/projects/{uuid4()}/areas")

    assert response.status_code == 401


def test_create_site_area_requires_authentication(client):
    response = client.post(
        f"/projects/{uuid4()}/areas",
        json=AREA_PAYLOAD,
        headers={"X-Request-ID": str(uuid4())},
    )

    assert response.status_code == 401


def test_create_site_area_requires_csrf(
    client,
    authenticated_headers,
    project_id,
):
    authenticated_headers.pop("X-CSRF-Token")

    response = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 403


def test_create_site_area_invalid_csrf(
    client,
    authenticated_headers,
    project_id,
):
    authenticated_headers["X-CSRF-Token"] = "invalid"

    response = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"building": ""},
        {"building": "   "},
    ],
)
def test_create_site_area_invalid_building(
    client,
    authenticated_headers,
    project_id,
    payload,
):
    response = client.post(
        f"/projects/{project_id}/areas",
        json=payload,
        headers=authenticated_headers,
    )

    assert response.status_code == 422


def test_create_site_area_missing_request_id(
    client,
    authenticated_headers,
    project_id,
):
    authenticated_headers.pop("X-Request-ID")

    response = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 422


def test_create_site_area_invalid_request_id(
    client,
    authenticated_headers,
    project_id,
):
    authenticated_headers["X-Request-ID"] = "invalid-uuid"

    response = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 422


def test_create_site_area_nonexistent_project(
    client,
    authenticated_headers,
):
    response = client.post(
        f"/projects/{uuid4()}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 404


def test_list_site_areas_nonexistent_project(
    client,
    authenticated_headers,
):
    response = client.get(f"/projects/{uuid4()}/areas")

    assert response.status_code == 404


def test_contractor_cannot_create_site_area(
    client,
    authenticated_headers,
    project_id,
    test_user,
    db_session,
):
    membership = db_session.get(
        ProjectMember,
        (UUID(project_id), UUID(test_user["id"])),
    )

    membership.role = "contractor"
    db_session.commit()

    response = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 403


def test_contractor_can_list_site_areas(
    client,
    authenticated_headers,
    project_id,
    test_user,
    db_session,
):
    created = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert created.status_code == 201

    membership = db_session.get(
        ProjectMember,
        (UUID(project_id), UUID(test_user["id"])),
    )

    membership.role = "contractor"
    db_session.commit()

    response = client.get(f"/projects/{project_id}/areas")

    assert response.status_code == 200
    assert response.json() == [created.json()]


def test_inactive_member_cannot_create_site_area(
    client,
    authenticated_headers,
    project_id,
    test_user,
    db_session,
):
    membership = db_session.get(
        ProjectMember,
        (UUID(project_id), UUID(test_user["id"])),
    )

    membership.active = False
    db_session.commit()

    response = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 404


def test_inactive_member_cannot_list_site_areas(
    client,
    project_id,
    test_user,
    db_session,
):
    membership = db_session.get(
        ProjectMember,
        (UUID(project_id), UUID(test_user["id"])),
    )

    membership.active = False
    db_session.commit()

    response = client.get(f"/projects/{project_id}/areas")

    assert response.status_code == 404


def test_site_area_creation_in_archived_project(
    client,
    authenticated_headers,
    project_id,
    db_session,
):
    project = db_session.get(
        Project,
        UUID(project_id),
    )

    project.status = "archived"
    db_session.commit()

    response = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 409


def test_site_area_idempotent_replay(
    client,
    authenticated_headers,
    project_id,
    test_user,
    db_session,
):
    first = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    second = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json() == second.json()

    area_count = db_session.scalar(
        select(func.count())
        .select_from(SiteArea)
        .where(SiteArea.project_id == UUID(project_id))
    )

    receipt_count = db_session.scalar(
        select(func.count())
        .select_from(RequestReceipt)
        .where(
            RequestReceipt.actor_id == UUID(test_user["id"]),
            RequestReceipt.request_id == UUID(authenticated_headers["X-Request-ID"]),
        )
    )

    assert area_count == 1
    assert receipt_count == 1


def test_site_area_idempotency_conflict(
    client,
    authenticated_headers,
    project_id,
    db_session,
):
    first = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    second = client.post(
        f"/projects/{project_id}/areas",
        json={
            **AREA_PAYLOAD,
            "room": "Room 205",
        },
        headers=authenticated_headers,
    )

    assert first.status_code == 201
    assert second.status_code == 409

    assert second.json()["detail"] == ("Request ID already used with different input")

    area_count = db_session.scalar(
        select(func.count())
        .select_from(SiteArea)
        .where(SiteArea.project_id == UUID(project_id))
    )

    assert area_count == 1


def test_site_area_replay_after_permission_revocation(
    client,
    authenticated_headers,
    project_id,
    test_user,
    db_session,
):
    first = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert first.status_code == 201

    membership = db_session.get(
        ProjectMember,
        (UUID(project_id), UUID(test_user["id"])),
    )

    membership.role = "contractor"
    db_session.commit()

    replay = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert replay.status_code == 403


def test_site_areas_are_isolated_by_project(
    client,
    authenticated_headers,
    project_id,
):
    created = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert created.status_code == 201

    authenticated_headers["X-Request-ID"] = str(uuid4())

    second_project = client.post(
        "/projects",
        json={"name": "Second Project"},
        headers=authenticated_headers,
    )

    assert second_project.status_code == 201

    second_project_id = second_project.json()["project"]["id"]

    response = client.get(f"/projects/{second_project_id}/areas")

    assert response.status_code == 200
    assert response.json() == []


def test_request_id_conflict_across_projects(
    client,
    authenticated_headers,
    project_id,
):
    first = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert first.status_code == 201

    original_request_id = authenticated_headers["X-Request-ID"]

    authenticated_headers["X-Request-ID"] = str(uuid4())

    second_project = client.post(
        "/projects",
        json={"name": "Second Project"},
        headers=authenticated_headers,
    )

    assert second_project.status_code == 201

    second_project_id = second_project.json()["project"]["id"]

    authenticated_headers["X-Request-ID"] = original_request_id

    response = client.post(
        f"/projects/{second_project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert response.status_code == 409


def test_request_id_conflict_across_operations(
    client,
    authenticated_headers,
    project_id,
):
    first = client.post(
        f"/projects/{project_id}/areas",
        json=AREA_PAYLOAD,
        headers=authenticated_headers,
    )

    assert first.status_code == 201

    response = client.post(
        "/projects",
        json={"name": "Conflicting Operation"},
        headers=authenticated_headers,
    )

    assert response.status_code == 409
