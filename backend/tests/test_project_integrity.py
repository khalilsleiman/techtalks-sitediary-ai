from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.core.security import hash_password
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.site_area import SiteArea
from app.models.user import User
from app.schemas.project import ProjectCreate
from app.schemas.site_area import SiteAreaCreate
from app.services import project_service, site_area_service


@pytest.fixture
def second_user(db_session):
    password = "TestSecondEngineer123!"

    user = User(
        email="second.engineer@example.com",
        full_name="Second Test Engineer",
        password_hash=hash_password(password),
        is_active=True,
        can_create_projects=True,
    )

    db_session.add(user)
    db_session.commit()

    return {
        "id": str(user.id),
        "email": user.email,
        "password": password,
    }


def login_user(client, user):
    client.cookies.clear()

    response = client.post(
        "/auth/login",
        json={
            "email": user["email"],
            "password": user["password"],
        },
    )

    assert response.status_code == 200

    return {
        "X-CSRF-Token": response.headers["X-CSRF-Token"],
        "X-Request-ID": str(uuid4()),
    }


def create_test_project(client, headers):
    response = client.post(
        "/projects",
        json={"name": "Integrity Test Project"},
        headers=headers,
    )

    assert response.status_code == 201

    return response.json()["project"]["id"]


def test_projects_are_isolated_between_users(
    client,
    test_user,
    second_user,
):
    headers = login_user(client, test_user)

    create_test_project(client, headers)

    login_user(client, second_user)

    response = client.get("/projects")

    assert response.status_code == 200
    assert response.json() == []


def test_nonmember_cannot_list_site_areas(
    client,
    test_user,
    second_user,
):
    headers = login_user(client, test_user)

    project_id = create_test_project(client, headers)

    login_user(client, second_user)

    response = client.get(f"/projects/{project_id}/areas")

    assert response.status_code == 404


def test_nonmember_cannot_create_site_area(
    client,
    test_user,
    second_user,
):
    headers = login_user(client, test_user)

    project_id = create_test_project(client, headers)

    second_headers = login_user(client, second_user)

    response = client.post(
        f"/projects/{project_id}/areas",
        json={"building": "Unauthorized Building"},
        headers=second_headers,
    )

    assert response.status_code == 404


def test_request_ids_are_isolated_between_users(
    client,
    test_user,
    second_user,
    db_session,
):
    request_id = str(uuid4())

    first_headers = login_user(client, test_user)
    first_headers["X-Request-ID"] = request_id

    first = client.post(
        "/projects",
        json={"name": "First User Project"},
        headers=first_headers,
    )

    second_headers = login_user(client, second_user)
    second_headers["X-Request-ID"] = request_id

    second = client.post(
        "/projects",
        json={"name": "Second User Project"},
        headers=second_headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201

    assert first.json()["project"]["id"] != second.json()["project"]["id"]

    receipt_count = db_session.scalar(
        select(func.count())
        .select_from(RequestReceipt)
        .where(RequestReceipt.request_id == UUID(request_id))
    )

    assert receipt_count == 2


def test_project_creation_rolls_back_on_failure(
    db_session,
    test_user,
    monkeypatch,
):
    user_id = UUID(test_user["id"])
    user = db_session.get(User, user_id)
    request_id = uuid4()

    original_complete_request = project_service.complete_request

    def simulate_failure(*args, **kwargs):
        raise RuntimeError("Simulated transaction failure")

    monkeypatch.setattr(
        project_service,
        "complete_request",
        simulate_failure,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated transaction failure",
    ):
        project_service.create_project(
            db=db_session,
            user=user,
            data=ProjectCreate(name="Rollback Project"),
            request_id=request_id,
        )

    project_count = db_session.scalar(
        select(func.count()).select_from(Project).where(Project.created_by == user_id)
    )

    membership_count = db_session.scalar(
        select(func.count())
        .select_from(ProjectMember)
        .where(ProjectMember.user_id == user_id)
    )

    receipt = db_session.get(
        RequestReceipt,
        (user_id, request_id),
    )

    assert project_count == 0
    assert membership_count == 0
    assert receipt is None

    # Restore the service and retry the failed operation.
    monkeypatch.setattr(
        project_service,
        "complete_request",
        original_complete_request,
    )

    result = project_service.create_project(
        db=db_session,
        user=user,
        data=ProjectCreate(name="Rollback Project"),
        request_id=request_id,
    )

    assert result.project.name == "Rollback Project"


def test_site_area_creation_rolls_back_on_failure(
    db_session,
    test_user,
    monkeypatch,
):
    user_id = UUID(test_user["id"])
    user = db_session.get(User, user_id)

    project = project_service.create_project(
        db=db_session,
        user=user,
        data=ProjectCreate(name="Area Rollback Project"),
        request_id=uuid4(),
    )

    project_id = UUID(str(project.project.id))
    request_id = uuid4()

    original_complete_request = site_area_service.complete_request

    def simulate_failure(*args, **kwargs):
        raise RuntimeError("Simulated transaction failure")

    monkeypatch.setattr(
        site_area_service,
        "complete_request",
        simulate_failure,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated transaction failure",
    ):
        site_area_service.create_site_area(
            db=db_session,
            user=user,
            project_id=project_id,
            data=SiteAreaCreate(building="Rollback Building"),
            request_id=request_id,
        )

    area_count = db_session.scalar(
        select(func.count())
        .select_from(SiteArea)
        .where(SiteArea.project_id == project_id)
    )

    receipt = db_session.get(
        RequestReceipt,
        (user_id, request_id),
    )

    assert area_count == 0
    assert receipt is None

    # Restore the service and retry the failed operation.
    monkeypatch.setattr(
        site_area_service,
        "complete_request",
        original_complete_request,
    )

    result = site_area_service.create_site_area(
        db=db_session,
        user=user,
        project_id=project_id,
        data=SiteAreaCreate(building="Rollback Building"),
        request_id=request_id,
    )

    assert result.building == "Rollback Building"
