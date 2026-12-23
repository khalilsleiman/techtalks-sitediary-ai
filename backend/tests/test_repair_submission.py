"""SDA-16 acceptance criteria: contractors submit repair evidence."""

from io import BytesIO
from uuid import uuid4

from PIL import Image
from sqlalchemy import select

from app.models.defect import Defect
from app.models.defect_status_history import DefectStatusHistory
from app.models.user import User
from tests.test_contractor_dashboard import site  # noqa: F401  (reuse the fixture)


def png(color="red"):
    buffer = BytesIO()
    Image.new("RGB", (64, 64), color).save(buffer, format="PNG")
    return buffer.getvalue()


def submit(client, site, defect_id, version, *, photos=1, notes=None, key=None):
    files = [("photos", (f"repair{i}.png", png(), "image/png")) for i in range(photos)]
    files.append(("expected_version", (None, str(version))))
    if notes is not None:
        files.append(("notes", (None, notes)))
    return client.post(
        f"/defects/{defect_id}/repair-submissions",
        files=files,
        headers={
            "X-CSRF-Token": site["csrf"](),
            "Idempotency-Key": str(key or uuid4()),
        },
    )


def assigned(site, contractor="contractor1"):
    return site["assign"](site["approved_defect"](), contractor)


def test_assigned_contractor_submits_repair(client, site, db_session):
    defect_id = assigned(site)
    site["view_as"]("contractor1")

    response = submit(client, site, defect_id, 3, photos=2, notes="Crack filled and sealed")

    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["attempt_no"] == 1
    assert data["status"] == "Repair submitted"
    assert data["version"] == 4
    assert len(data["photo_ids"]) == 2
    assert data["notes"] == "Crack filled and sealed"

    event = db_session.scalars(
        select(DefectStatusHistory)
        .where(DefectStatusHistory.defect_id == defect_id)
        .order_by(DefectStatusHistory.sequence_no.desc())
    ).first()
    assert event.new_status == "Repair submitted"
    assert str(event.submission_id) == data["submission_id"]
    assert event.actor_id == site["people"]["contractor1"].id
    assert event.changed_at is not None


def test_photos_are_required(client, site):
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    assert submit(client, site, defect_id, 3, photos=0).status_code == 422


def test_other_contractor_and_engineer_cannot_submit(client, site, site):
    defect_id = assigned(site, "contractor2")
    site["view_as"]("contractor1")
    assert submit(client, site, defect_id, 3).status_code == 404

    site["as_engineer"]()
    assert submit(client, site, defect_id, 3).status_code == 403


def test_second_submission_waits_for_review(client, site):
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    assert submit(client, site, defect_id, 3).status_code == 201
    assert submit(client, site, defect_id, 4).status_code == 409


def test_resubmission_after_rejection_keeps_old_evidence(client, site, db_session):
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    first = submit(client, site, defect_id, 3, notes="First try").json()["data"]

    # The review story owns rejection; set the state directly here.
    defect = db_session.get(Defect, defect_id)
    defect.status = "Rejected"
    db_session.commit()

    second = submit(client, site, defect_id, defect.version, notes="Second try")
    assert second.status_code == 201, second.text
    assert second.json()["data"]["attempt_no"] == 2

    attempts = client.get(f"/defects/{defect_id}/repair-submissions").json()
    assert [a["attempt_no"] for a in attempts] == [1, 2]
    assert attempts[0]["notes"] == "First try"
    assert attempts[0]["photo_ids"] == first["photo_ids"]


def test_engineer_sees_notes_and_photos(client, site):
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    data = submit(client, site, defect_id, 3, notes="Replaced tile").json()["data"]

    site["as_engineer"]()
    attempts = client.get(f"/defects/{defect_id}/repair-submissions")
    assert attempts.status_code == 200
    attempt = attempts.json()[0]
    assert attempt["notes"] == "Replaced tile"
    assert attempt["photo_ids"] == data["photo_ids"]

    photo = client.get(
        f"/defects/{defect_id}/repair-submissions/"
        f"{data['submission_id']}/photos/{data['photo_ids'][0]}"
    )
    assert photo.status_code == 200
    assert photo.headers["content-type"] == "image/png"


def test_retry_with_same_key_returns_same_attempt(client, site):
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    key = uuid4()
    first = submit(client, site, defect_id, 3, key=key)
    again = submit(client, site, defect_id, 3, key=key)
    assert first.status_code == 201 and again.status_code in (200, 201)
    assert again.json()["data"]["submission_id"] == first.json()["data"]["submission_id"]