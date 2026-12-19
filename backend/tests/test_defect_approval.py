from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, update

from app.models.defect import Defect
from app.models.photo import Photo
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.user import User
from app.services import defect_approval
from app.services.audit import get_history, record_transition
from app.services.workflow import DefectStatus, InvalidTransitionError, ProjectRole


@pytest.fixture
def draft(inspection, register_draft):
    project, _, area, token = inspection
    response = register_draft(
        f"/projects/{project.id}/defects",
        {"area_id": str(area.id), "description": "Hairline crack"},
        {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())},
    )
    assert response.status_code == 201
    return UUID(response.json()["id"])


def headers(token):
    return {"X-CSRF-Token": token, "Idempotency-Key": str(uuid4())}


def submit(client, draft, headers, **fields):
    return client.post(
        f"/defects/{draft}/approval",
        headers=headers,
        json={"expected_version": 1, "description": "Confirmed crack", **fields},
    )


def test_review_approve_retry_and_assignment_gate(
    client, inspection, draft, db_session, test_user, bucket
):
    project, member, _, _ = inspection
    creator = db_session.get(User, member.user_id)
    engineer = User(
        email="reviewer@example.com",
        full_name="Reviewer",
        password_hash=creator.password_hash,
    )
    db_session.add(engineer)
    db_session.flush()
    db_session.add(
        ProjectMember(project_id=project.id, user_id=engineer.id, role="engineer")
    )
    db_session.commit()
    client.cookies.clear()
    login = client.post(
        "/auth/login", json={"email": engineer.email, "password": test_user["password"]}
    )
    token = login.headers["X-CSRF-Token"]
    key = headers(token)
    collection = f"/projects/{project.id}/defects"
    record = f"{collection}/{draft}"
    assert client.get(collection).json()[0]["status"] == "Draft"
    photos = client.get(record + "/photos").json()
    originals = dict(bucket.objects)
    assert photos and originals
    defect = db_session.get(Defect, draft)
    with pytest.raises(InvalidTransitionError):
        record_transition(
            db_session, defect, DefectStatus.ASSIGNED, engineer.id, ProjectRole.ENGINEER
        )

    response = submit(client, draft, key, category="  Structural ")
    assert response.status_code == 200, response.text
    approved = response.json()
    assert approved == {
        "success": True,
        "data": {
            "defect_id": str(draft),
            "status": "Approved",
            "description": "Confirmed crack",
            "category": "Structural",
            "version": 2,
        },
    }
    assert submit(client, draft, key, category="Structural").json() == approved
    assert submit(client, draft, key, description="Changed input").status_code == 409
    assert submit(client, draft, headers(token), expected_version=2).status_code == 409
    assert client.get(collection).json() == [client.get(record).json()]
    assert client.get(record).json()["status"] == "Approved"
    assert client.get(record + "/photos").json() == photos
    assert bucket.objects == originals
    assert (
        client.get(f"{record}/photos/{photos[0]['id']}").content in originals.values()
    )
    history = get_history(db_session, draft)
    assert [(e.previous_status, e.new_status, e.actor_id) for e in history] == [
        (None, "Draft", creator.id),
        ("Draft", "Approved", engineer.id),
    ]
    assert history[1].changed_at.utcoffset() is not None
    record_transition(
        db_session, defect, DefectStatus.ASSIGNED, engineer.id, ProjectRole.ENGINEER
    )
    assert defect.status == "Assigned"


def test_invalid_review_and_missing_evidence_preserve_draft(
    client, inspection, draft, db_session
):
    _, member, _, token = inspection
    key = headers(token)
    for changes in (
        {"description": " \t"},
        {"category": "  "},
        {"status": "Assigned"},
        {"expected_version": 0},
        {"expected_version": True},
        {"description": "x" * 4001},
        {"category": "bad\x00category"},
    ):
        assert submit(client, draft, key, **changes).status_code == 422
    assert (
        client.post(
            f"/defects/{draft}/approval", json={"expected_version": 1}, headers=key
        ).status_code
        == 422
    )
    assert submit(client, draft, key, expected_version=3).status_code == 409
    db_session.execute(delete(Photo).where(Photo.defect_id == draft))
    db_session.commit()
    response = submit(client, draft, key)
    assert response.status_code == 422 and "photograph" in response.json()["detail"]
    assert (
        db_session.get(RequestReceipt, (member.user_id, UUID(key["Idempotency-Key"])))
        is None
    )
    defect = db_session.get(Defect, draft)
    assert (defect.status, defect.description, defect.version) == (
        "Draft",
        "Hairline crack",
        1,
    )
    assert [e.new_status for e in get_history(db_session, draft)] == ["Draft"]


def test_approval_enforces_membership_archive_and_csrf(
    client, inspection, draft, db_session
):
    project, member, _, token = inspection
    key = headers(token)
    assert submit(client, draft, {"Idempotency-Key": str(uuid4())}).status_code == 403
    assert submit(client, uuid4(), key).status_code == 404
    project.status = "archived"
    db_session.commit()
    assert submit(client, draft, key).status_code == 409
    project.status = "active"
    member.role = "contractor"
    db_session.commit()
    assert submit(client, draft, key).status_code == 404
    member.role = "engineer"
    member.active = False
    db_session.commit()
    assert submit(client, draft, key).status_code == 404
    client.cookies.clear()
    assert submit(client, draft, key).status_code == 401
    assert [e.new_status for e in get_history(db_session, draft)] == ["Draft"]


def test_approval_is_atomic_on_audit_failure(
    client, inspection, draft, db_session, monkeypatch
):
    _, member, _, token = inspection
    key = headers(token)

    def fail_after_audit(*args):
        record_transition(*args)
        raise RuntimeError("audit failed")

    with monkeypatch.context() as patch:
        patch.setattr(defect_approval, "record_transition", fail_after_audit)
        with pytest.raises(RuntimeError, match="audit failed"):
            submit(client, draft, key)
    defect = db_session.get(Defect, draft)
    assert (defect.status, defect.description, defect.version) == (
        "Draft",
        "Hairline crack",
        1,
    )
    assert (
        db_session.get(RequestReceipt, (member.user_id, UUID(key["Idempotency-Key"])))
        is None
    )
    assert len(get_history(db_session, draft)) == 1
    assert submit(client, draft, key).status_code == 200


def test_approval_rechecks_archived_project_under_lock(
    client, inspection, draft, db_session
):
    project, _, _, token = inspection
    # The database changed after this session loaded the project.
    db_session.execute(
        update(Project)
        .where(Project.id == project.id)
        .values(status="archived")
        .execution_options(synchronize_session=False)
    )
    assert project.status == "active"
    assert submit(client, draft, headers(token)).status_code == 409
    assert db_session.get(Defect, draft).status == "Draft"
    assert len(get_history(db_session, draft)) == 1


def test_engineer_in_another_project_cannot_approve(
    client, inspection, draft, db_session, test_user
):
    _, member, _, _ = inspection
    engineer = User(
        email="other-site@example.com",
        full_name="Other site engineer",
        password_hash=db_session.get(User, member.user_id).password_hash,
    )
    db_session.add(engineer)
    db_session.flush()
    other = Project(name="Other project", created_by=engineer.id)
    db_session.add(other)
    db_session.flush()
    db_session.add(
        ProjectMember(project_id=other.id, user_id=engineer.id, role="engineer")
    )
    db_session.commit()
    client.cookies.clear()
    login = client.post(
        "/auth/login", json={"email": engineer.email, "password": test_user["password"]}
    )
    key = headers(login.headers["X-CSRF-Token"])
    assert submit(client, draft, key).status_code == 404
    assert len(get_history(db_session, draft)) == 1


def test_replay_requires_current_membership(client, inspection, draft, db_session):
    _, member, _, token = inspection
    key = headers(token)
    assert submit(client, draft, key).status_code == 200
    member.active = False
    db_session.commit()
    assert submit(client, draft, key).status_code == 404
    assert len(get_history(db_session, draft)) == 2


def test_stale_approval_after_edit_and_manual_retry(
    client, inspection, draft, db_session, monkeypatch
):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "openai_api_key", "")
    project, _, _, token = inspection
    record = f"/projects/{project.id}/defects/{draft}"
    assert submit(client, draft, {"X-CSRF-Token": token}).status_code == 422
    assert (
        submit(client, draft, {**headers(token), "Idempotency-Key": "bad"}).status_code
        == 422
    )
    changed = client.patch(
        record,
        json={"expected_version": 1, "description": "Updated on site"},
        headers={"X-CSRF-Token": token, "X-Request-ID": str(uuid4())},
    )
    assert changed.status_code == 200
    assert submit(client, draft, headers(token)).status_code == 409
    assert client.get(record).json() == changed.json()
    assert len(get_history(db_session, draft)) == 1
    approved = submit(client, draft, headers(token), expected_version=2)
    assert approved.status_code == 200
    assert approved.json()["data"]["version"] == 3
    assert approved.json()["data"]["category"] is None
    assert len(get_history(db_session, draft)) == 2
