"""End-to-end defect lifecycle test (PRD v1.2 section 6, TDD v1.2 section 8.3).

The test plays three users through the reference scenario by calling the API,
exactly as the website would:

    1. engineer1  creates the defect with the original photo      -> Draft
    2. engineer1  approves it with the exact description          -> Approved
    3. engineer1  assigns it to contractor1 with a due date       -> Assigned
    4. contractor1 submits repair attempt 1 with a photo          -> Repair submitted
    5. contractor1 tries to close it himself                      -> refused (403)
    6. engineer2  rejects attempt 1                               -> Rejected
    7. contractor1 submits repair attempt 2 with a photo          -> Repair submitted
    8. engineer2  verifies attempt 2                              -> Closed
    9. engineer2  downloads the defect PDF

It is SKIPPED until every feature exists. To activate it:
  - replace each "TODO" route/field below with the real one from the code,
  - make sure the seed data exists (users, Test Project A, the area),
  - delete the `pytestmark = pytest.mark.skip(...)` line.

Routes marked "TDD" come from TDD section 5.2 and should already be correct.
"""

import uuid
from datetime import date, timedelta
from io import BytesIO

import pytest
from PIL import Image

pytestmark = pytest.mark.skip(
    reason="Waiting for defects, assignment, repair and auth features (SDA E2E story)."
)


DESCRIPTION = (
    "Diagonal plaster crack, about 40 cm, at the top-right corner of the bedroom window."
)
PROJECT_NAME = "Test Project A"
AREA_NAME = "Block A / Floor 3 / Apt 3B / Bedroom"

# TODO: emails used by the seed script. Passwords come from environment
# variables (never written in code), e.g. SEED_PASSWORD.
USERS = {
    "engineer1": "engineer1@example.test",
    "engineer2": "engineer2@example.test",
    "contractor1": "contractor1@example.test",
}

EXPECTED_STATUSES = [
    "Draft",
    "Approved",
    "Assigned",
    "Repair submitted",
    "Rejected",
    "Repair submitted",
    "Closed",
]


def fake_photo(name: str, color: str) -> tuple[str, bytes, str]:
    buffer = BytesIO()
    Image.new("RGB", (640, 480), color).save(buffer, format="JPEG")
    return (name, buffer.getvalue(), "image/jpeg")



class UserClient:
    def __init__(self, http, email: str, password: str):
        self.http = http
        self.csrf_token: str | None = None
        self._login(email, password)

    def _login(self, email: str, password: str) -> None:
        # TODO: real login route and body (Khalil's auth feature).
        response = self.http.post("/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        # TODO: where the API returns the CSRF token (TDD 6.3 requires one
        # for every state-changing request).
        self.csrf_token = response.json()["data"].get("csrf_token")

    def _headers(self) -> dict[str, str]:
        headers = {"Idempotency-Key": str(uuid.uuid4())}  # TDD 5.2
        if self.csrf_token:
            headers["X-CSRF-Token"] = self.csrf_token  # TODO: real header name
        return headers

    def get(self, path: str):
        return self.http.get(path)

    def post(self, path: str, **kwargs):
        return self.http.post(path, headers=self._headers(), **kwargs)

    def put(self, path: str, **kwargs):
        return self.http.put(path, headers=self._headers(), **kwargs)



@pytest.fixture
def app():
    from app.main import app as fastapi_app  

    return fastapi_app


@pytest.fixture
def make_user(app):
    import os

    from fastapi.testclient import TestClient

    password = os.environ["SEED_PASSWORD"]  # TODO: match the seed script

    def _make(name: str) -> UserClient:
        return UserClient(TestClient(app), USERS[name], password)

    return _make


def find_project_and_area(engineer: UserClient) -> tuple[str, str]:
    # TODO: real routes for listing projects and areas (API-01 / API-03).
    projects = engineer.get("/projects").json()["data"]
    project = next(p for p in projects if p["name"] == PROJECT_NAME)
    areas = engineer.get(f"/projects/{project['id']}/areas").json()["data"]
    area = next(a for a in areas if a["name"] == AREA_NAME)
    return project["id"], area["id"]


def history_of(user: UserClient, defect_id: str) -> list[dict]:
    # TODO: confirm route once the history endpoint exists (Karim).
    response = user.get(f"/defects/{defect_id}/history")
    assert response.status_code == 200, response.text
    return response.json()["data"]




def test_reference_defect_lifecycle(make_user):
    engineer1 = make_user("engineer1")
    engineer2 = make_user("engineer2")
    contractor1 = make_user("contractor1")
    project_id, area_id = find_project_and_area(engineer1)

    # Step 1: engineer1 registers the defect -> Draft (API-07)
    # TODO: real route and field names (Hadi's feature).
    response = engineer1.post(
        f"/projects/{project_id}/defects",
        data={"area_id": area_id},
        files=[("photos", fake_photo("before_crack.jpg", "gray"))],
    )
    assert response.status_code == 201, response.text
    defect = response.json()["data"]
    defect_id, version = defect["defect_id"], defect["version"]
    assert defect["status"] == "Draft"

    # Step 2: engineer1 approves with the exact description -> Approved (API-11, TDD)
    response = engineer1.post(
        f"/defects/{defect_id}/approval",
        json={"expected_version": version, "description": DESCRIPTION},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "Approved"
    assert data["description"] == DESCRIPTION  
    version = data["version"]

    # Step 3: engineer1 assigns to contractor1 -> Assigned (API-12)
    # TODO: real route, and how a contractor is identified (Asaad's feature).
    response = engineer1.post(
        f"/defects/{defect_id}/assignment",
        json={
            "expected_version": version,
            "contractor_email": USERS["contractor1"],
            "due_date": (date.today() + timedelta(days=5)).isoformat(),
        },
    )
    assert response.status_code in (200, 201), response.text
    data = response.json()["data"]
    assert data["status"] == "Assigned"
    version = data["version"]

    # Step 4: contractor1 submits attempt 1 -> Repair submitted (API-13, TDD)
    response = contractor1.post(
        f"/defects/{defect_id}/repair-submissions",
        data={"expected_version": str(version)},
        files=[("photos", fake_photo("after_repair_1.jpg", "orange"))],
    )
    assert response.status_code == 201, response.text
    attempt1 = response.json()["data"]
    assert attempt1["status"] == "Repair submitted"
    assert attempt1["attempt_no"] == 1
    version = attempt1["version"]

    # Step 5: contractor1 tries to close his own repair -> 403, nothing changes (API-14, TDD)
    response = contractor1.put(
        f"/defects/{defect_id}/repair-submissions/{attempt1['submission_id']}/review",
        json={"expected_version": version, "decision": "Verified"},
    )
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert len(history_of(engineer1, defect_id)) == 4 

    # Step 6: engineer2 rejects attempt 1 -> Rejected (API-14, TDD)
    response = engineer2.put(
        f"/defects/{defect_id}/repair-submissions/{attempt1['submission_id']}/review",
        json={"expected_version": version, "decision": "Rejected"},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "Rejected"
    version = data["version"]

    # Step 7: contractor1 submits attempt 2 -> Repair submitted (API-13, TDD)
    response = contractor1.post(
        f"/defects/{defect_id}/repair-submissions",
        data={"expected_version": str(version)},
        files=[("photos", fake_photo("after_repair_2.jpg", "green"))],
    )
    assert response.status_code == 201, response.text
    attempt2 = response.json()["data"]
    assert attempt2["attempt_no"] == 2
    assert attempt2["submission_id"] != attempt1["submission_id"] 
    version = attempt2["version"]

    # Step 8: engineer2 verifies attempt 2 -> Closed (API-14, TDD)
    response = engineer2.put(
        f"/defects/{defect_id}/repair-submissions/{attempt2['submission_id']}/review",
        json={"expected_version": version, "decision": "Verified"},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "Closed"
    assert data["decision"] == "Verified"
    assert data["reviewed_at"]  

    # The audit history: exactly seven events, in order, with the right people
    events = history_of(engineer1, defect_id)
    assert [e["new_status"] for e in events] == EXPECTED_STATUSES
    # TODO: confirm field names returned by the history endpoint.
    assert [e["actor_name"] for e in events] == [
        "engineer1", "engineer1", "engineer1",
        "contractor1", "engineer2", "contractor1", "engineer2",
    ]
    assert all(e["changed_at"] for e in events)

    # Step 9: engineer2 downloads the PDF (API-15)
    # TODO: real route once the PDF endpoint exists (Karim).
    response = engineer2.get(f"/defects/{defect_id}/report.pdf")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"

    from pypdf import PdfReader

    reader = PdfReader(BytesIO(response.content))
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert DESCRIPTION[:30] in text
    assert "Rejected" in text and "Verified" in text
    assert sum(len(page.images) for page in reader.pages) == 3  
