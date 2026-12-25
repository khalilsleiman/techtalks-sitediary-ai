"""Browser and environment contracts for the integrated application."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.main import app


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_database_driver_and_browser_origin(scheme):
    suffix = "db.invalid:5432/site?sslmode=require"
    settings = Settings(
        _env_file=None,
        database_url=f"{scheme}://{suffix}",
        frontend_origin="https://app.example.com/",
    )
    assert settings.database_url == f"postgresql+psycopg://{suffix}"
    assert settings.frontend_origin == "https://app.example.com"


@pytest.mark.parametrize(
    "origin", ["*", "https://*.example.com", "https://example.com/ui"]
)
def test_credentialed_cors_requires_an_exact_origin(origin):
    with pytest.raises(ValidationError, match="frontend_origin"):
        Settings(_env_file=None, frontend_origin=origin)


@pytest.mark.parametrize(
    "secret", [" ", "replace-with-long-random-value", "REPLACE_WITH_RANDOM_SECRET"]
)
def test_session_secret_requires_configuration(secret):
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, session_secret=secret)
    assert "session_secret" in str(exc.value)
    assert "input_value" not in str(exc.value)


def test_credentialed_review_preflight_and_session_cookie(
    client, test_user, monkeypatch
):
    settings = get_settings()
    monkeypatch.setattr(settings, "cookie_secure", True)
    origin = settings.frontend_origin
    headers = {
        "Origin": origin,
        "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "content-type,x-csrf-token,idempotency-key,x-request-id",
    }
    path = "/defects/d/repair-submissions/s/review"
    allowed = client.options(path, headers=headers)
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == origin
    assert allowed.headers["access-control-allow-credentials"] == "true"
    denied = client.options(
        path, headers={**headers, "Origin": "https://unrelated.invalid"}
    )
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers

    login = client.post(
        "/auth/login",
        headers={"Origin": origin},
        json={"email": test_user["email"], "password": test_user["password"]},
    )
    assert login.status_code == 200
    attrs = {
        part.strip().lower() for part in login.headers["set-cookie"].split(";")[1:]
    }
    assert {"secure", "httponly", "samesite=lax", "path=/"} <= attrs
    assert not any(attr.startswith("domain=") for attr in attrs)
    me = client.get("/auth/me", headers={"Origin": origin})
    for response in [login, me]:
        assert response.headers["access-control-allow-origin"] == origin
        assert (
            "x-csrf-token" in response.headers["access-control-expose-headers"].lower()
        )
        assert response.headers["x-csrf-token"] == login.headers["x-csrf-token"]


def test_repair_upload_contract():
    post = app.openapi()["paths"]["/defects/{defect_id}/repair-submissions"]["post"]
    content = post["requestBody"]["content"]
    assert set(content) == {"multipart/form-data"}
    schema = content["multipart/form-data"]["schema"]
    assert set(schema["required"]) == {"photos", "expected_version"}
    assert "notes" in schema["properties"]
    photos = schema["properties"]["photos"]
    assert photos["items"]["format"] == "binary"
    assert (photos["minItems"], photos["maxItems"]) == (1, 5)


@pytest.mark.parametrize(
    ("path", "status"), [("/health", 200), ("/auth/me", 401), ("/missing", 404)]
)
def test_proxy_cache_policy(client, path, status):
    response = client.get(path)
    assert response.status_code == status
    assert "no-store" in response.headers["cache-control"]
