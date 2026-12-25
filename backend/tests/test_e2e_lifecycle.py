"""Real API through closure. Only object storage and account setup are fixtures."""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.photo import Photo
from app.models.repair_submission import RepairSubmission
from app.models.user import User
from app.services.audit import record_transition
from app.services.workflow import DefectStatus, ProjectRole
from tests.test_contractor_dashboard import add_member

EXPECTED_STATUSES = [
    "Draft",
    "Approved",
    "Assigned",
    "Repair submitted",
    "Rejected",
    "Repair submitted",
    "Closed",
]
DESCRIPTION = "Diagonal plaster crack at the upper corner of the bedroom window."


def login(client, email, password):
    client.cookies.clear()
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.headers["X-CSRF-Token"]


def headers(token):
    return {
        "X-CSRF-Token": token,
        "X-Request-ID": str(uuid4()),
        "Idempotency-Key": str(uuid4()),
    }


def assign(client, path, token, user, version):
    response = client.post(
        path + "/assignment",
        headers=headers(token),
        json={
            "expected_version": version,
            "contractor_id": str(user.id),
            "due_date": (datetime.now(UTC).date() + timedelta(days=7)).isoformat(),
        },
    )
    assert response.status_code == 200, response.text


@pytest.fixture
def assigned(client, db_session, test_user, register_draft):
    engineer = db_session.get(User, UUID(test_user["id"]))
    crew = [
        User(
            email=name + "@example.com",
            full_name=name.title() + " Crew",
            password_hash=engineer.password_hash,
        )
        for name in ("north", "south")
    ]
    db_session.add_all(crew)
    db_session.commit()
    token = login(client, engineer.email, test_user["password"])

    def create(path, body):
        response = client.post(path, headers=headers(token), json=body)
        assert response.status_code == 201, response.text
        return response.json()

    project = (
        "/projects/" + create("/projects", {"name": "Harbour House"})["project"]["id"]
    )
    for user in crew:
        create(project + "/members", {"email": user.email, "role": "contractor"})
    area = create(
        project + "/areas",
        {"building": "East wing", "floor": "Level 3", "room": "Bedroom"},
    )
    draft = register_draft(
        project + "/defects",
        {"area_id": area["id"], "description": DESCRIPTION},
        headers(token),
    )
    assert draft.status_code == 201, draft.text
    path = "/defects/" + draft.json()["id"]
    approval = client.post(
        path + "/approval",
        headers=headers(token),
        json={"expected_version": 1, "description": DESCRIPTION},
    )
    assert approval.status_code == 200, approval.text
    assign(client, path, token, crew[0], 2)
    return project, path, crew, engineer


def test_manual_handover(client, assigned, test_user, bucket):
    project, path, (first, second), engineer = assigned
    history = path + "/history"
    pdf = path + "/report.pdf"

    def switch(user):
        return login(client, user.email, test_user["password"])

    events = client.get(history).json()
    assert [e["new_status"] for e in events] == EXPECTED_STATUSES[:3]
    assert len(PdfReader(BytesIO(client.get(pdf).content)).pages[0].images) == 1
    reads = bucket.reads
    switch(second)
    assert client.get(history).status_code == 404
    switch(first)
    assert client.get(history).json() == events
    assert client.get(pdf).status_code == 403
    token = switch(engineer)
    assign(client, path, token, second, 3)
    switch(first)
    assert client.get(history).status_code == client.get(pdf).status_code == 404
    assert bucket.reads == reads
    switch(second)
    assert client.get(history).json() == events
    token = switch(engineer)
    assert (
        "South Crew"
        in PdfReader(BytesIO(client.get(pdf).content)).pages[0].extract_text()
    )
    assert (
        client.patch(
            f"{project}/members/{first.id}",
            headers=headers(token),
            json={"active": False, "expected_version": 1},
        ).status_code
        == 200
    )
    for method in ("PATCH", "PUT", "DELETE"):
        assert (
            client.request(method, history, headers=headers(token)).status_code == 405
        )
    assert client.get(history).json() == events
    switch(first)
    assert client.get(history).status_code == 404


def verify_closed(client, path):
    events = client.get(path + "/history").json()
    assert [e["sequence_no"] for e in events] == list(range(1, 8))
    assert [e["new_status"] for e in events] == EXPECTED_STATUSES
    assert [e["attempt_no"] for e in events[3:]] == [1, 1, 2, 2]
    ids = [e["submission_id"] for e in events[3:]]
    assert ids[0] == ids[1] != ids[2] == ids[3] and all(ids)
    assert [e["rejection_reason"] for e in events] == [None] * 4 + [
        "Seal the remaining gap",
        None,
        None,
    ]
    report = PdfReader(BytesIO(client.get(path + "/report.pdf").content))
    assert sum(len(page.images) for page in report.pages) == 3
    text = " ".join(page.extract_text() for page in report.pages)
    for value in (
        "Seal the remaining gap",
        "Rejected",
        "Verified",
        "Attempt 1",
        "Attempt 2",
        "Closed",
    ):
        assert value in text


@pytest.mark.parametrize("handover", [False, True])
def test_fixture_repair_history(
    client, assigned, db_session, bucket, test_user, handover
):
    """Synthetic downstream data exercises the real history and PDF routes."""
    _, path, (first, second), engineer = assigned
    defect = db_session.get(Defect, UUID(path.split("/")[-1]))
    assignment = db_session.scalar(
        select(DefectAssignment).where(DefectAssignment.defect_id == defect.id)
    )
    for number, decision in enumerate(("Rejected", "Verified"), 1):
        if number == 2 and handover:
            db_session.commit()
            token = login(client, engineer.email, test_user["password"])
            assign(client, path, token, second, defect.version)
            assignment = db_session.scalar(
                select(DefectAssignment).where(
                    DefectAssignment.defect_id == defect.id,
                    DefectAssignment.ended_at.is_(None),
                )
            )
        attempt = RepairSubmission(
            defect_id=defect.id, assignment_id=assignment.id, attempt_no=number
        )
        db_session.add(attempt)
        db_session.flush()
        key = str(attempt.id)
        data = BytesIO()
        Image.new("RGB", (10, 10), "orange" if number == 1 else "green").save(
            data, format="PNG"
        )
        bucket.objects[key] = data.getvalue()
        db_session.add(
            Photo(
                defect_id=defect.id,
                submission_id=attempt.id,
                storage_key=key,
                media_type="image/png",
                uploaded_by=assignment.contractor_id,
            )
        )
        record_transition(
            db_session,
            defect,
            DefectStatus.REPAIR_SUBMITTED,
            assignment.contractor_id,
            ProjectRole.CONTRACTOR,
            attempt.id,
        )
        attempt.decision = decision
        attempt.reviewed_by = engineer.id
        attempt.reviewed_at = datetime.now(UTC)
        if number == 1:
            attempt.rejection_reason = "Seal the remaining gap"
        record_transition(
            db_session,
            defect,
            DefectStatus.REJECTED if number == 1 else DefectStatus.CLOSED,
            engineer.id,
            ProjectRole.ENGINEER,
            attempt.id,
        )
    db_session.commit()
    db_session.expire_all()
    verify_closed(client, path)
    if handover:
        from app.services.report_service import build_report

        report = build_report(db_session, defect)
        assert report.contractor_name == second.full_name
        assert [a.contractor_name for a in report.attempts] == [
            first.full_name,
            second.full_name,
        ]


def test_manual_reference_lifecycle(client, assigned, test_user, db_session):
    project, path, (crew, _), engineer = assigned
    reviewer = add_member(
        db_session,
        UUID(project.split("/")[-1]),
        "reviewer@example.com",
        "engineer",
        engineer.password_hash,
    )
    repairs = path + "/repair-submissions"

    def repair(version, color):
        token = login(client, crew.email, test_user["password"])
        image = BytesIO()
        Image.new("RGB", (12, 12), color).save(image, format="PNG")
        response = client.post(
            repairs,
            headers=headers(token),
            data={"expected_version": str(version), "notes": color},
            files={"photos": ("repair.png", image.getvalue(), "image/png")},
        )
        assert response.status_code == 201, response.text
        data = response.json()["data"]
        url = f"{repairs}/{data['submission_id']}/review"
        assert (
            client.put(
                url,
                headers=headers(token),
                json={"decision": "Verified", "expected_version": version + 1},
            ).status_code
            == 403
        )
        return url

    first = repair(3, "orange")
    token = login(client, reviewer.email, test_user["password"])
    result = client.put(
        first,
        headers=headers(token),
        json={
            "decision": "Rejected",
            "expected_version": 4,
            "rejection_reason": "Seal the remaining gap",
        },
    )
    assert result.status_code == 200, result.text
    original = client.get(repairs).json()[0]
    photo = f"{repairs}/{original['submission_id']}/photos/{original['photo_ids'][0]}"
    evidence = client.get(photo)
    assert evidence.status_code == 200
    second = repair(5, "green")
    assert (
        client.get(path + "/history").json()[4]["rejection_reason"]
        == "Seal the remaining gap"
    )
    token = login(client, reviewer.email, test_user["password"])
    assert (
        client.put(
            first,
            headers=headers(token),
            json={"decision": "Verified", "expected_version": 6},
        ).status_code
        == 409
    )
    result = client.put(
        second,
        headers=headers(token),
        json={"decision": "Verified", "expected_version": 6},
    )
    assert result.status_code == 200, result.text
    attempts = client.get(repairs).json()
    assert attempts[0] == original
    assert client.get(photo).content == evidence.content
    assert [(a["notes"], a["decision"]) for a in attempts] == [
        ("orange", "Rejected"),
        ("green", "Verified"),
    ]
    verify_closed(client, path)


def test_repair_reason_constraints(assigned, db_session):
    _, path, _, engineer = assigned
    defect_id = UUID(path.split("/")[-1])
    assignment = db_session.scalar(
        select(DefectAssignment).where(DefectAssignment.defect_id == defect_id)
    )
    for decision, reason in [
        ("Rejected", None),
        ("Rejected", " \t\n"),
        ("Verified", "wrong"),
        (None, "pending"),
    ]:
        with (
            pytest.raises(IntegrityError, match="ck_repair_reason"),
            db_session.begin_nested(),
        ):
            db_session.add(
                RepairSubmission(
                    defect_id=defect_id,
                    assignment_id=assignment.id,
                    attempt_no=1,
                    decision=decision,
                    rejection_reason=reason,
                    reviewed_by=engineer.id if decision else None,
                    reviewed_at=datetime.now(UTC) if decision else None,
                )
            )
            db_session.flush()


@pytest.fixture(autouse=True)
def ai_disabled(monkeypatch):
    """Every test in this file runs with AI unavailable (no API key), which
    proves the manual workflow does not depend on AI."""
    monkeypatch.setattr(get_settings(), "openai_api_key", "")


def test_contractor_cannot_approve_or_reject(
    client, assigned, test_user, register_draft
):
    project, path, (crew, _), engineer = assigned
    repairs = path + "/repair-submissions"

    def history(defect_path):
        login(client, engineer.email, test_user["password"])
        return client.get(defect_path + "/history").json()

    # A contractor cannot approve a draft.
    token = login(client, engineer.email, test_user["password"])
    area_id = client.get(project + "/areas").json()[0]["id"]
    draft = register_draft(
        project + "/defects",
        {"area_id": area_id, "description": "Loose skirting board in the hallway."},
        headers(token),
    )
    assert draft.status_code == 201, draft.text
    draft_path = "/defects/" + draft.json()["id"]

    token = login(client, crew.email, test_user["password"])
    approval = client.post(
        draft_path + "/approval",
        headers=headers(token),
        json={"expected_version": 1, "description": "Approved by a contractor"},
    )
    assert approval.status_code in (403, 404)
    assert [e["new_status"] for e in history(draft_path)] == ["Draft"]

    # A contractor cannot reject their own repair.
    token = login(client, crew.email, test_user["password"])
    image = BytesIO()
    Image.new("RGB", (12, 12), "orange").save(image, format="PNG")
    submitted = client.post(
        repairs,
        headers=headers(token),
        data={"expected_version": "3", "notes": "patched"},
        files={"photos": ("repair.png", image.getvalue(), "image/png")},
    )
    assert submitted.status_code == 201, submitted.text
    review = f"{repairs}/{submitted.json()['data']['submission_id']}/review"

    rejection = client.put(
        review,
        headers=headers(token),
        json={
            "decision": "Rejected",
            "expected_version": 4,
            "rejection_reason": "Rejected by a contractor",
        },
    )
    assert rejection.status_code == 403
    assert [e["new_status"] for e in history(path)] == EXPECTED_STATUSES[:4]
