"""Audit history: record_transition() and GET /defects/{id}/history.

Covers the Jira story "Implement immutable defect audit history":
- creation writes the first event (nothing -> Draft)
- an allowed transition appends exactly one event with the next number
- a refused transition changes nothing and adds no event
- project engineers and the currently assigned contractor can read the
  history; everyone else gets 404
"""

from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.core.security import hash_password
from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.defect_status_history import DefectStatusHistory
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.site_area import SiteArea
from app.models.user import User
from app.services.audit import record_transition
from app.services.workflow import (
    DefectStatus,
    ForbiddenTransitionError,
    InvalidTransitionError,
    ProjectRole,
)

PASSWORD = "HistoryTest123!"


def make_user(db_session, email: str, full_name: str) -> User:
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(PASSWORD),
        is_active=True,
        can_create_projects=False,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def login(client, email: str, password: str = PASSWORD) -> str:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.headers["X-CSRF-Token"]


def history_count(db_session, defect_id: UUID) -> int:
    return db_session.scalar(
        select(func.count())
        .select_from(DefectStatusHistory)
        .where(DefectStatusHistory.defect_id == defect_id)
    )


@pytest.fixture
def defect(client, test_user, db_session, register_draft):
    """A project with one engineer and one Draft defect created through the API."""
    engineer_id = UUID(test_user["id"])

    project = Project(name="History test project", created_by=engineer_id)
    db_session.add(project)
    db_session.flush()

    area = SiteArea(project_id=project.id, building="Block A")
    db_session.add_all(
        [
            ProjectMember(project_id=project.id, user_id=engineer_id, role="engineer"),
            area,
        ]
    )
    db_session.commit()

    token = login(client, test_user["email"], test_user["password"])
    response = register_draft(
        f"/projects/{project.id}/defects",
        {"area_id": str(area.id), "description": "Crack near the bedroom window"},
        {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())},
    )
    assert response.status_code == 201, response.text

    return {
        "id": UUID(response.json()["id"]),
        "project_id": project.id,
        "engineer_id": engineer_id,
    }


def history_url(defect_id) -> str:
    return f"/defects/{defect_id}/history"


# --- Writing events ---------------------------------------------------------


def test_creation_writes_first_event(client, defect, test_user):
    response = client.get(history_url(defect["id"]))

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"

    events = response.json()
    assert len(events) == 1
    assert events[0]["sequence_no"] == 1
    assert events[0]["previous_status"] is None
    assert events[0]["new_status"] == "Draft"
    assert events[0]["actor_id"] == test_user["id"]
    assert events[0]["actor_name"] == test_user["full_name"]
    assert events[0]["submission_id"] is None


def test_allowed_transition_appends_one_event(client, defect, db_session):
    record = db_session.get(Defect, defect["id"])
    version_before = record.version

    event = record_transition(
        db_session,
        record,
        DefectStatus.APPROVED,
        actor_id=defect["engineer_id"],
        actor_role=ProjectRole.ENGINEER,
    )
    db_session.commit()

    assert event.sequence_no == 2
    assert record.status == "Approved"
    assert record.version == version_before + 1

    events = client.get(history_url(defect["id"])).json()
    assert [e["sequence_no"] for e in events] == [1, 2]
    assert [e["new_status"] for e in events] == ["Draft", "Approved"]
    assert events[1]["previous_status"] == "Draft"


@pytest.mark.parametrize(
    ("new_status", "role", "error"),
    [
        (DefectStatus.APPROVED, ProjectRole.CONTRACTOR, ForbiddenTransitionError),
        (DefectStatus.CLOSED, ProjectRole.ENGINEER, InvalidTransitionError),
    ],
)
def test_refused_transition_changes_nothing(
    defect, db_session, new_status, role, error
):
    record = db_session.get(Defect, defect["id"])
    version_before = record.version

    with pytest.raises(error):
        record_transition(
            db_session,
            record,
            new_status,
            actor_id=defect["engineer_id"],
            actor_role=role,
        )

    assert record.status == "Draft"
    assert record.version == version_before
    assert history_count(db_session, defect["id"]) == 1


# --- Reading the history ----------------------------------------------------


def test_outsider_gets_404(client, defect, db_session):
    make_user(db_session, "outsider@example.com", "Outside User")
    login(client, "outsider@example.com")

    assert client.get(history_url(defect["id"])).status_code == 404


def test_unassigned_contractor_gets_404(client, defect, db_session):
    contractor = make_user(db_session, "contractor@example.com", "Site Contractor")
    db_session.add(
        ProjectMember(
            project_id=defect["project_id"],
            user_id=contractor.id,
            role="contractor",
        )
    )
    db_session.commit()
    login(client, "contractor@example.com")

    assert client.get(history_url(defect["id"])).status_code == 404


def test_assigned_contractor_can_read_history(client, defect, db_session):
    contractor = make_user(db_session, "assigned@example.com", "Assigned Contractor")
    db_session.add(
        ProjectMember(
            project_id=defect["project_id"],
            user_id=contractor.id,
            role="contractor",
        )
    )
    db_session.flush()
    db_session.add(
        DefectAssignment(
            project_id=defect["project_id"],
            defect_id=defect["id"],
            contractor_id=contractor.id,
            assigned_by=defect["engineer_id"],
            due_date=date.today(),
        )
    )
    db_session.commit()
    login(client, "assigned@example.com")

    response = client.get(history_url(defect["id"]))

    assert response.status_code == 200
    assert [e["new_status"] for e in response.json()] == ["Draft"]


def test_unknown_defect_gets_404(client, defect):
    assert client.get(history_url(uuid4())).status_code == 404


def test_history_requires_login(client, defect):
    client.cookies.clear()

    assert client.get(history_url(defect["id"])).status_code == 401


def test_invalid_defect_id_gets_422(client, defect):
    assert client.get(history_url("not-a-uuid")).status_code == 422


def test_inactive_account_loses_both_routes(client, defect, db_session, bucket):
    db_session.get(User, defect["engineer_id"]).is_active = False
    db_session.commit()
    for suffix in ("history", "report.pdf"):
        assert client.get(f"/defects/{defect['id']}/{suffix}").status_code == 401
    assert bucket.reads == 0


def test_rollback_restores_history_and_status(defect, db_session):
    record = db_session.get(Defect, defect["id"])
    with db_session.begin_nested() as transaction:
        record_transition(
            db_session,
            record,
            DefectStatus.APPROVED,
            defect["engineer_id"],
            ProjectRole.ENGINEER,
        )
        assert history_count(db_session, record.id) == 2
        transaction.rollback()
    assert record.status == "Draft"
    assert history_count(db_session, record.id) == 1
