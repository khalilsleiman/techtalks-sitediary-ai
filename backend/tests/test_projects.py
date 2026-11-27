from uuid import UUID, uuid4

from sqlalchemy import func, select

from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.user import User


def login_headers(client, test_user):
    """Authenticate the test user and return CSRF headers."""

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


def test_create_project_success(client, test_user, db_session):
    headers = login_headers(client, test_user)

    response = client.post(
        "/projects",
        json={"name": "Construction Project A"},
        headers=headers,
    )

    assert response.status_code == 201

    body = response.json()
    project = body["project"]
    membership = body["membership"]

    assert project["name"] == "Construction Project A"
    assert project["status"] == "active"
    assert project["created_by"] == test_user["id"]

    assert membership["project_id"] == project["id"]
    assert membership["user_id"] == test_user["id"]
    assert membership["role"] == "engineer"
    assert membership["active"] is True
    assert membership["removed_at"] is None

    stored_project = db_session.get(
        Project,
        UUID(project["id"]),
    )

    assert stored_project is not None


def test_list_projects_empty(client, test_user):
    login_headers(client, test_user)

    response = client.get("/projects")

    assert response.status_code == 200
    assert response.json() == []


def test_list_created_project(client, test_user):
    headers = login_headers(client, test_user)

    created = client.post(
        "/projects",
        json={"name": "Project A"},
        headers=headers,
    )

    assert created.status_code == 201

    response = client.get("/projects")

    assert response.status_code == 200

    projects = response.json()

    assert len(projects) == 1
    assert projects[0]["id"] == created.json()["project"]["id"]
    assert projects[0]["name"] == "Project A"
    assert projects[0]["role"] == "engineer"


def test_list_projects_requires_authentication(client):
    response = client.get("/projects")

    assert response.status_code == 401


def test_create_project_requires_authentication(client):
    response = client.post(
        "/projects",
        json={"name": "Unauthorized Project"},
        headers={"X-Request-ID": str(uuid4())},
    )

    assert response.status_code == 401


def test_create_project_requires_csrf(client, test_user):
    headers = login_headers(client, test_user)
    headers.pop("X-CSRF-Token")

    response = client.post(
        "/projects",
        json={"name": "Missing CSRF Project"},
        headers=headers,
    )

    assert response.status_code == 403


def test_create_project_invalid_csrf(client, test_user):
    headers = login_headers(client, test_user)
    headers["X-CSRF-Token"] = "invalid-token"

    response = client.post(
        "/projects",
        json={"name": "Invalid CSRF Project"},
        headers=headers,
    )

    assert response.status_code == 403


def test_create_project_empty_name(client, test_user):
    headers = login_headers(client, test_user)

    response = client.post(
        "/projects",
        json={"name": ""},
        headers=headers,
    )

    assert response.status_code == 422


def test_create_project_whitespace_name(client, test_user):
    headers = login_headers(client, test_user)

    response = client.post(
        "/projects",
        json={"name": "   "},
        headers=headers,
    )

    assert response.status_code == 422


def test_create_project_missing_name(client, test_user):
    headers = login_headers(client, test_user)

    response = client.post(
        "/projects",
        json={},
        headers=headers,
    )

    assert response.status_code == 422


def test_create_project_without_permission(
    client,
    test_user,
    db_session,
):
    user = db_session.get(User, UUID(test_user["id"]))

    user.can_create_projects = False
    db_session.commit()

    headers = login_headers(client, test_user)

    response = client.post(
        "/projects",
        json={"name": "Forbidden Project"},
        headers=headers,
    )

    assert response.status_code == 403


def test_create_project_missing_request_id(client, test_user):
    headers = login_headers(client, test_user)
    headers.pop("X-Request-ID")

    response = client.post(
        "/projects",
        json={"name": "Missing Request ID"},
        headers=headers,
    )

    assert response.status_code == 422


def test_create_project_invalid_request_id(client, test_user):
    headers = login_headers(client, test_user)
    headers["X-Request-ID"] = "invalid-uuid"

    response = client.post(
        "/projects",
        json={"name": "Invalid Request ID"},
        headers=headers,
    )

    assert response.status_code == 422


def test_create_project_idempotent_replay(
    client,
    test_user,
    db_session,
):
    headers = login_headers(client, test_user)

    payload = {"name": "Idempotent Project"}

    first = client.post(
        "/projects",
        json=payload,
        headers=headers,
    )

    second = client.post(
        "/projects",
        json=payload,
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json() == second.json()

    project_id = UUID(first.json()["project"]["id"])

    project_count = db_session.scalar(
        select(func.count())
        .select_from(Project)
        .where(
            Project.created_by == UUID(test_user["id"]),
            Project.name == payload["name"],
        )
    )

    membership_count = db_session.scalar(
        select(func.count())
        .select_from(ProjectMember)
        .where(ProjectMember.project_id == project_id)
    )

    receipt_count = db_session.scalar(
        select(func.count())
        .select_from(RequestReceipt)
        .where(
            RequestReceipt.actor_id == UUID(test_user["id"]),
            RequestReceipt.request_id == UUID(headers["X-Request-ID"]),
        )
    )

    assert project_count == 1
    assert membership_count == 1
    assert receipt_count == 1


def test_create_project_idempotency_conflict(
    client,
    test_user,
    db_session,
):
    headers = login_headers(client, test_user)

    first = client.post(
        "/projects",
        json={"name": "Original Project"},
        headers=headers,
    )

    second = client.post(
        "/projects",
        json={"name": "Different Project"},
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 409

    assert second.json()["detail"] == ("Request ID already used with different input")

    project_count = db_session.scalar(
        select(func.count())
        .select_from(Project)
        .where(Project.created_by == UUID(test_user["id"]))
    )

    assert project_count == 1


def test_same_project_name_with_different_request_ids(
    client,
    test_user,
):
    headers = login_headers(client, test_user)

    payload = {"name": "Shared Project Name"}

    first = client.post(
        "/projects",
        json=payload,
        headers=headers,
    )

    headers["X-Request-ID"] = str(uuid4())

    second = client.post(
        "/projects",
        json=payload,
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201

    assert first.json()["project"]["id"] != second.json()["project"]["id"]


def test_project_replay_after_membership_deactivation(
    client,
    test_user,
    db_session,
):
    headers = login_headers(client, test_user)

    payload = {"name": "Restricted Project"}

    first = client.post(
        "/projects",
        json=payload,
        headers=headers,
    )

    assert first.status_code == 201

    project_id = UUID(first.json()["project"]["id"])

    membership = db_session.get(
        ProjectMember,
        (project_id, UUID(test_user["id"])),
    )

    membership.active = False
    db_session.commit()

    replay = client.post(
        "/projects",
        json=payload,
        headers=headers,
    )

    assert replay.status_code == 404


def test_inactive_membership_excluded_from_project_list(
    client,
    test_user,
    db_session,
):
    headers = login_headers(client, test_user)

    created = client.post(
        "/projects",
        json={"name": "Inactive Membership Project"},
        headers=headers,
    )

    assert created.status_code == 201

    project_id = UUID(created.json()["project"]["id"])

    membership = db_session.get(
        ProjectMember,
        (project_id, UUID(test_user["id"])),
    )

    membership.active = False
    db_session.commit()

    response = client.get("/projects")

    assert response.status_code == 200
    assert response.json() == []
