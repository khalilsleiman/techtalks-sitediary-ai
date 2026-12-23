"""GET /defects/{id}/report.pdf (PRD R5, BR-06; TDD API-15).

The defect is created through the real API with one inspection photo, which
the `bucket` fixture stores in a fake in-memory bucket.
"""

from datetime import date
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from pypdf import PdfReader

from app.core.security import hash_password
from app.main import app
from app.models.defect_assignment import DefectAssignment
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.site_area import SiteArea
from app.models.user import User
from app.services.photo_storage import get_photo_storage

PASSWORD = "ReportTest123!"
DESCRIPTION = "Diagonal plaster crack at the top-right corner of the bedroom window"


def login(client, email: str, password: str = PASSWORD) -> str:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.headers["X-CSRF-Token"]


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


def add_contractor(db_session, project_id: UUID, email: str) -> User:
    contractor = make_user(db_session, email, "Site Contractor")
    db_session.add(
        ProjectMember(project_id=project_id, user_id=contractor.id, role="contractor")
    )
    db_session.commit()
    return contractor


@pytest.fixture
def defect(client, test_user, db_session, register_draft):
    """A project with one engineer and one Draft defect with one photo."""
    engineer_id = UUID(test_user["id"])

    project = Project(name="Report test project", created_by=engineer_id)
    db_session.add(project)
    db_session.flush()

    area = SiteArea(
        project_id=project.id, building="Block A", floor="Floor 3", room="Bedroom"
    )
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
        {"area_id": str(area.id), "description": DESCRIPTION},
        {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())},
    )
    assert response.status_code == 201, response.text

    created = response.json()
    return {
        "id": UUID(created["id"]),
        "reference_code": created["reference_code"],
        "project_id": project.id,
        "engineer_id": engineer_id,
    }


def report_url(defect_id) -> str:
    return f"/defects/{defect_id}/report.pdf"


def read_pdf(content: bytes) -> tuple[str, int]:
    reader = PdfReader(BytesIO(content))
    text = "\n".join(page.extract_text() for page in reader.pages)
    images = sum(len(page.images) for page in reader.pages)
    return text, images


# --- Engineer download ------------------------------------------------------


def test_engineer_downloads_pdf(client, defect, test_user):
    response = client.get(report_url(defect["id"]))

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    assert defect["reference_code"] in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")

    text, images = read_pdf(response.content)
    assert defect["reference_code"] in text
    assert "Report test project" in text
    assert "Block A / Floor 3 / Bedroom" in text
    assert DESCRIPTION in text
    assert test_user["full_name"] in text
    assert "Draft" in text
    assert "No repair has been submitted." in text
    assert images == 1  # the original inspection photo


def test_pdf_shows_responsible_contractor_and_due_date(client, defect, db_session):
    contractor = add_contractor(
        db_session, defect["project_id"], "assigned@example.com"
    )
    db_session.add(
        DefectAssignment(
            project_id=defect["project_id"],
            defect_id=defect["id"],
            contractor_id=contractor.id,
            assigned_by=defect["engineer_id"],
            due_date=date(2026, 12, 20),
        )
    )
    db_session.commit()

    text, _ = read_pdf(client.get(report_url(defect["id"])).content)

    assert "Site Contractor" in text
    assert "2026-12-20" in text


# --- Access -----------------------------------------------------------------


def test_assigned_contractor_gets_403(client, defect, db_session):
    contractor = add_contractor(
        db_session, defect["project_id"], "assigned@example.com"
    )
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

    assert client.get(report_url(defect["id"])).status_code == 403


def test_unassigned_contractor_gets_404(client, defect, db_session):
    add_contractor(db_session, defect["project_id"], "other@example.com")
    login(client, "other@example.com")

    assert client.get(report_url(defect["id"])).status_code == 404


def test_outsider_gets_404(client, defect, db_session):
    make_user(db_session, "outsider@example.com", "Outside User")
    login(client, "outsider@example.com")

    assert client.get(report_url(defect["id"])).status_code == 404


def test_unknown_defect_gets_404(client, defect):
    assert client.get(report_url(uuid4())).status_code == 404


def test_report_requires_login(client, defect):
    client.cookies.clear()

    assert client.get(report_url(defect["id"])).status_code == 401


# --- Failure ----------------------------------------------------------------


class BrokenStorage:
    """Storage whose every read fails, as if R2 were down."""

    def open(self, key):
        raise RuntimeError("storage is down")


def test_unavailable_photo_gets_503_not_incomplete_pdf(client, defect):
    app.dependency_overrides[get_photo_storage] = BrokenStorage
    try:
        response = client.get(report_url(defect["id"]))
    finally:
        app.dependency_overrides.pop(get_photo_storage, None)

    assert response.status_code == 503
    assert response.headers["content-type"] != "application/pdf"
