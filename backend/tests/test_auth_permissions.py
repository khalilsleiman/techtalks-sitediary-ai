import pytest

from app.models.user import User


@pytest.mark.parametrize("permission", [True, False])
def test_login_returns_project_creation_permission(
    client,
    db_session,
    test_user,
    permission,
):
    from uuid import UUID

    user = db_session.get(User, UUID(str(test_user["id"])))
    assert user is not None

    user.can_create_projects = permission
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert response.status_code == 200
    assert response.json()["user"]["can_create_projects"] is permission


@pytest.mark.parametrize("permission", [True, False])
def test_me_returns_project_creation_permission(
    client,
    db_session,
    test_user,
    permission,
):
    from uuid import UUID

    user = db_session.get(User, UUID(str(test_user["id"])))
    assert user is not None

    user.can_create_projects = permission
    db_session.commit()

    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    response = client.get("/auth/me")

    assert response.status_code == 200
    assert response.json()["can_create_projects"] is permission
