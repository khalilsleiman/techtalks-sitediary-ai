from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.session import UserSession
from app.models.user import User
from app.services.auth_service import hash_token


def test_login_success(client, test_user):
    response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["user"]["id"] == test_user["id"]
    assert data["user"]["email"] == test_user["email"]
    assert data["user"]["full_name"] == test_user["full_name"]
    assert data["user"]["is_active"] is True

    assert "sitediary_session" in response.cookies
    assert response.headers.get("X-CSRF-Token")
    assert response.headers.get("Cache-Control") == "no-store"
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "password_hash" not in data["user"]


def test_login_wrong_password(client, test_user):
    response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"
    assert "sitediary_session" not in response.cookies


def test_login_unknown_email(client):
    response = client.post(
        "/auth/login",
        json={
            "email": "unknown@example.com",
            "password": "UnknownPassword123!",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"
    assert "sitediary_session" not in response.cookies


def test_login_invalid_email_format(client):
    response = client.post(
        "/auth/login",
        json={
            "email": "invalid-email",
            "password": "TestPassword123!",
        },
    )

    assert response.status_code == 422


def test_login_empty_password(client, test_user):
    response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": "",
        },
    )

    assert response.status_code == 422


def test_logout_without_csrf(client, test_user):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    response = client.post("/auth/logout")

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid CSRF token"

    # A rejected logout must not revoke the session.
    assert client.get("/auth/me").status_code == 200


def test_logout_invalid_csrf(client, test_user):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    response = client.post(
        "/auth/logout",
        headers={
            "X-CSRF-Token": "invalid-token",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid CSRF token"

    assert client.get("/auth/me").status_code == 200


def test_logout_success(client, test_user):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    csrf_token = login_response.headers["X-CSRF-Token"]

    response = client.post(
        "/auth/logout",
        headers={
            "X-CSRF-Token": csrf_token,
        },
    )

    assert response.status_code == 204
    assert response.content == b""
    assert "sitediary_session" not in client.cookies


def test_logout_without_authentication(client):
    response = client.post("/auth/logout")

    assert response.status_code == 401


def test_access_after_logout(client, test_user):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    csrf_token = login_response.headers["X-CSRF-Token"]
    session_token = login_response.cookies["sitediary_session"]

    logout_response = client.post(
        "/auth/logout",
        headers={
            "X-CSRF-Token": csrf_token,
        },
    )

    assert logout_response.status_code == 204
    assert client.get("/auth/me").status_code == 401

    # Replay the revoked session token.
    client.cookies.set(
        "sitediary_session",
        session_token,
    )

    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session"


def test_me_without_authentication(client):
    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_me_authenticated(client, test_user):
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
    assert response.json()["id"] == test_user["id"]
    assert response.json()["email"] == test_user["email"]


def test_session_idle_timeout(client, test_user, db_session):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    token = login_response.cookies["sitediary_session"]

    session = db_session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )

    assert session is not None

    now = datetime.now(UTC)

    session.created_at = now - timedelta(minutes=40)
    session.last_seen_at = now - timedelta(minutes=31)
    session.expires_at = session.created_at + timedelta(hours=8)

    db_session.commit()

    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session"


def test_session_absolute_expiration(client, test_user, db_session):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    token = login_response.cookies["sitediary_session"]

    session = db_session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )

    assert session is not None

    now = datetime.now(UTC)

    session.created_at = now - timedelta(hours=8, minutes=5)
    session.expires_at = now - timedelta(minutes=5)
    session.last_seen_at = now - timedelta(minutes=10)

    db_session.commit()

    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session"

    assert session is not None

    now = datetime.now(UTC)

    session.created_at = now - timedelta(hours=9)
    session.expires_at = now - timedelta(hours=1)
    session.last_seen_at = now - timedelta(hours=1, minutes=1)

    db_session.commit()

    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired session"


def test_inactive_user_login(client, test_user, db_session):
    user = db_session.scalar(select(User).where(User.email == test_user["email"]))

    assert user is not None

    user.is_active = False
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert response.status_code == 401
    assert "sitediary_session" not in response.cookies


def test_login_account_rate_limit(client, test_user):
    credentials = {
        "email": test_user["email"],
        "password": "WrongPassword123!",
    }

    # The first five attempts are allowed.
    for _ in range(5):
        response = client.post(
            "/auth/login",
            json=credentials,
        )

        assert response.status_code == 401

    # The sixth attempt must be blocked.
    response = client.post(
        "/auth/login",
        json=credentials,
    )

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    assert "sitediary_session" not in response.cookies


def test_login_ip_rate_limit(client):
    # Use different accounts to isolate the IP limit.
    for attempt in range(20):
        response = client.post(
            "/auth/login",
            json={
                "email": f"unknown{attempt}@example.com",
                "password": "WrongPassword123!",
            },
        )

        assert response.status_code == 401

    # The twenty-first attempt must be blocked.
    response = client.post(
        "/auth/login",
        json={
            "email": "another@example.com",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0


def test_rate_limit_blocks_valid_credentials(client, test_user):
    for _ in range(5):
        response = client.post(
            "/auth/login",
            json={
                "email": test_user["email"],
                "password": "WrongPassword123!",
            },
        )

        assert response.status_code == 401

    # Even correct credentials must respect the limit.
    response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert response.status_code == 429
    assert "sitediary_session" not in response.cookies


def test_rate_limit_expiration(client, test_user, monkeypatch):
    from app.core import rate_limiter

    current_time = [1000.0]

    monkeypatch.setattr(
        rate_limiter.time,
        "monotonic",
        lambda: current_time[0],
    )

    credentials = {
        "email": test_user["email"],
        "password": "WrongPassword123!",
    }

    # Exhaust the account rate limit.
    for _ in range(5):
        response = client.post(
            "/auth/login",
            json=credentials,
        )

        assert response.status_code == 401

    # Verify that additional attempts are blocked.
    response = client.post(
        "/auth/login",
        json=credentials,
    )

    assert response.status_code == 429

    # Simulate 61 seconds passing.
    current_time[0] += 61

    # Verify that valid credentials work again.
    response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert response.status_code == 200
    assert "sitediary_session" in response.cookies


def test_verify_login_password_valid():
    from app.core.security import (
        hash_password,
        verify_login_password,
    )

    password = "SecureTestPassword123!"
    password_hash = hash_password(password)

    assert (
        verify_login_password(
            password,
            password_hash,
        )
        is True
    )


def test_verify_login_password_invalid():
    from app.core.security import (
        hash_password,
        verify_login_password,
    )

    password_hash = hash_password("SecureTestPassword123!")

    assert (
        verify_login_password(
            "WrongPassword123!",
            password_hash,
        )
        is False
    )


def test_unknown_account_uses_dummy_hash(monkeypatch):
    from app.core import security

    verification_calls = []

    def mock_verify_password(password, password_hash):
        verification_calls.append(password_hash)
        return True

    monkeypatch.setattr(
        security,
        "verify_password",
        mock_verify_password,
    )

    result = security.verify_login_password(
        password="TestPassword123!",
        password_hash=None,
    )

    assert result is False

    assert verification_calls == [security.DUMMY_PASSWORD_HASH]


def test_failed_login_logging(client, test_user, caplog):
    import logging

    wrong_password = "SensitiveWrongPassword123!"

    with caplog.at_level(
        logging.WARNING,
        logger="app.api.auth",
    ):
        response = client.post(
            "/auth/login",
            json={
                "email": test_user["email"],
                "password": wrong_password,
            },
        )

    assert response.status_code == 401

    assert "Authentication failed" in caplog.text
    assert "endpoint=/auth/login" in caplog.text
    assert "status_code=401" in caplog.text
    assert test_user["id"] in caplog.text

    # Ensure sensitive credentials are not logged.
    assert wrong_password not in caplog.text
    assert test_user["password"] not in caplog.text
    assert test_user["email"] not in caplog.text


def test_unknown_account_logging(client, caplog):
    import logging

    unknown_email = "unknown@example.com"
    password = "SensitivePassword123!"

    with caplog.at_level(
        logging.WARNING,
        logger="app.api.auth",
    ):
        response = client.post(
            "/auth/login",
            json={
                "email": unknown_email,
                "password": password,
            },
        )

    assert response.status_code == 401

    assert "Authentication failed" in caplog.text
    assert "user_id=unknown" in caplog.text
    assert "status_code=401" in caplog.text

    # Ensure sensitive credentials are not logged.
    assert unknown_email not in caplog.text
    assert password not in caplog.text


def test_csrf_token_recovery(client, test_user):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    original_token = login_response.headers["X-CSRF-Token"]

    me_response = client.get("/auth/me")

    assert me_response.status_code == 200
    assert me_response.headers["X-CSRF-Token"] == original_token
    assert me_response.headers["Cache-Control"] == "no-store"


def test_csrf_token_consistency(client, test_user):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    first_response = client.get("/auth/me")
    second_response = client.get("/auth/me")

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    assert (
        first_response.headers["X-CSRF-Token"]
        == second_response.headers["X-CSRF-Token"]
    )


def test_csrf_recovery_without_authentication(client):
    response = client.get("/auth/me")

    assert response.status_code == 401
    assert "X-CSRF-Token" not in response.headers


def test_logout_with_recovered_csrf_token(client, test_user):
    login_response = client.post(
        "/auth/login",
        json={
            "email": test_user["email"],
            "password": test_user["password"],
        },
    )

    assert login_response.status_code == 200

    me_response = client.get("/auth/me")

    assert me_response.status_code == 200

    recovered_token = me_response.headers["X-CSRF-Token"]

    logout_response = client.post(
        "/auth/logout",
        headers={"X-CSRF-Token": recovered_token},
    )

    assert logout_response.status_code == 204

    assert client.get("/auth/me").status_code == 401
