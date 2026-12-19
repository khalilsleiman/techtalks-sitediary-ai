"""Session and CSRF behavior across the authenticated write dependencies."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models.project import Project
from app.models.request_receipt import RequestReceipt
from app.models.session import UserSession
from app.models.site_area import SiteArea
from app.models.user import User


def write_headers(token):
    return {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())}


@pytest.mark.parametrize("reason", ["idle", "expired", "inactive", "revoked"])
def test_formerly_valid_session_cannot_write(client, inspection, db_session, reason):
    project, member, _, token = inspection
    session = db_session.scalar(select(UserSession))
    now = datetime.now(UTC)
    session.created_at = now - timedelta(hours=9 if reason == "expired" else 1)
    session.last_seen_at = now - timedelta(minutes=31 if reason == "idle" else 5)
    if reason == "expired":
        session.expires_at = now - timedelta(minutes=1)
    elif reason == "inactive":
        db_session.get(User, member.user_id).is_active = False
    elif reason == "revoked":
        session.revoked_at = now
    db_session.commit()
    previous = session.last_seen_at
    response = client.post(
        f"/projects/{project.id}/areas",
        json={"building": "Blocked"},
        headers=write_headers(token),
    )
    assert response.status_code == 401
    db_session.refresh(session)
    assert session.last_seen_at == previous
    assert (
        db_session.scalar(select(SiteArea).where(SiteArea.building == "Blocked"))
        is None
    )
    assert db_session.scalar(select(RequestReceipt)) is None


def test_csrf_failure_does_not_refresh_or_reserve_request(
    client, inspection, db_session
):
    _, _, _, token = inspection
    session = db_session.scalar(select(UserSession))
    previous = session.last_seen_at
    headers = write_headers("invalid")
    payload = {"name": "Retry project"}
    response = client.post("/projects", headers=headers, json=payload)
    assert response.status_code == 403
    assert response.json() == {"detail": "Invalid CSRF token"}
    db_session.refresh(session)
    assert session.last_seen_at == previous
    assert (
        db_session.scalar(select(Project).where(Project.name == payload["name"]))
        is None
    )
    assert db_session.scalar(select(RequestReceipt)) is None
    headers["X-CSRF-Token"] = token
    assert client.post("/projects", headers=headers, json=payload).status_code == 201
