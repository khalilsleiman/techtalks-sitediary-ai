"""SDA-16 acceptance criteria: contractors submit repair evidence."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.defect import Defect
from app.models.defect_status_history import DefectStatusHistory
from app.models.project_member import ProjectMember
from app.models.repair_submission import RepairSubmission
from app.models.request_receipt import RequestReceipt
from app.schemas.assignment import AssignmentRequest
from app.services.audit import get_history
from app.services.defect_assignment import assign_defect
from app.services.inspection_images import InspectionImage
from app.services.repair_submission import submit_repair
from tests.test_defect_assignment import due

pytest_plugins = ["tests.test_approval_concurrency", "tests.test_contractor_dashboard"]


def png(color="red"):
    buffer = BytesIO()
    Image.new("RGB", (64, 64), color).save(buffer, format="PNG")
    return buffer.getvalue()


def submit(
    client, site, defect_id, version, *, photos=1, notes=None, key=None, image=None
):
    files = [
        (
            "photos",
            (f"repair{i}.png", image if image is not None else png(), "image/png"),
        )
        for i in range(photos)
    ]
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

    response = submit(
        client, site, defect_id, 3, photos=2, notes="Crack filled and sealed"
    )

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


def test_other_contractor_and_engineer_cannot_submit(client, site):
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
    assert attempts[1]["notes"] == "Second try"
    assert attempts[1]["photo_ids"] != first["photo_ids"]
    assert client.get(photo_path(defect_id, first)).status_code == 200
    events = [
        e
        for e in get_history(db_session, defect_id)
        if e.new_status == "Repair submitted"
    ]
    assert [str(e.submission_id) for e in events] == [
        a["submission_id"] for a in attempts
    ]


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
    assert (
        again.json()["data"]["submission_id"] == first.json()["data"]["submission_id"]
    )


def photo_path(defect_id, data):
    return f"/defects/{defect_id}/repair-submissions/{data['submission_id']}/photos/{data['photo_ids'][0]}"


@pytest.mark.parametrize(
    "case,status",
    [
        ("stale", 409),
        ("reassigned", 404),
        ("inactive", 404),
        ("archived", 409),
        ("storage", 503),
    ],
)
def test_failed_submission_has_no_side_effects(
    case, status, client, site, db_session, bucket
):
    defect_id = assigned(site)
    actor = site["people"]["contractor1"].id
    if case == "reassigned":
        site["assign"](defect_id, "contractor2", version=3)
    if case == "inactive":
        db_session.get(ProjectMember, (site["project"].id, actor)).active = False
    if case == "archived":
        site["project"].status = "archived"
    if case == "storage":
        bucket.fail_at = bucket.writes + 2
    db_session.commit()
    site["view_as"]("contractor1")
    before = bucket.objects.copy()
    version = db_session.get(Defect, defect_id).version
    key = uuid4()
    result = submit(
        client,
        site,
        defect_id,
        version - 1 if case == "stale" else version,
        photos=2,
        key=key,
    )
    assert result.status_code == status, result.text
    db_session.expire_all()
    defect = db_session.get(Defect, defect_id)
    assert (defect.status, defect.version) == ("Assigned", version)
    assert db_session.get(RequestReceipt, (actor, key)) is None
    assert (
        db_session.scalar(
            select(RepairSubmission).where(RepairSubmission.defect_id == defect_id)
        )
        is None
    )
    assert len(get_history(db_session, defect_id)) == 3
    assert bucket.objects == before
    if case == "storage":
        assert (
            submit(client, site, defect_id, version, photos=2, key=key).status_code
            == 201
        )


def test_private_attempt_and_photo_scope(client, site, bucket):
    defect_id, other = assigned(site), assigned(site)
    site["view_as"]("contractor1")
    data = submit(client, site, defect_id, 3).json()["data"]
    second = submit(client, site, other, 3).json()["data"]
    assert client.get(photo_path(other, data)).status_code == 404
    assert (
        client.get(
            photo_path(defect_id, {**data, "submission_id": second["submission_id"]})
        ).status_code
        == 404
    )
    site["view_as"]("contractor2")
    assert client.get(f"/defects/{defect_id}/repair-submissions").status_code == 404
    assert client.get(photo_path(defect_id, data)).status_code == 404
    assert bucket.reads == 0


def test_upload_validation(client, site, bucket):
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    writes = bucket.writes
    for params, status in [
        ({"image": b"not a PNG"}, 415),
        ({"image": b""}, 422),
        ({"image": bytes(10 * 1024 * 1024 + 1)}, 413),
        ({"photos": 6}, 413),
        ({"notes": "x" * 4001}, 422),
        ({"notes": "bad\0text"}, 422),
    ]:
        assert submit(client, site, defect_id, 3, **params).status_code == status
    assert bucket.writes == writes
    assert submit(client, site, defect_id, 3, notes="x" * 4000).status_code == 201


def test_receipt_binds_entire_payload(client, site, db_session):
    defect_id = assigned(site)
    site["view_as"]("contractor1")
    key = uuid4()
    assert submit(client, site, defect_id, 3, key=key).status_code == 201
    for params in [{"version": 4}, {"notes": "changed"}, {"image": png("blue")}]:
        result = submit(client, site, defect_id, key=key, **{"version": 3, **params})
        assert result.status_code == 409
        assert "different input" in result.json()["detail"]
    assert len(get_history(db_session, defect_id)) == 4


@pytest.mark.parametrize("replay", [True, False])
def test_concurrent_repairs(test_engine, committed_draft, bucket, replay):
    defect_id, (engineer, crew) = committed_draft
    with Session(test_engine) as db:
        defect = db.get(Defect, defect_id)
        db.get(ProjectMember, (defect.project_id, crew)).role = "contractor"
        defect.status, defect.version = "Approved", 2
        db.commit()
        assign_defect(
            db,
            defect_id,
            engineer,
            uuid4(),
            AssignmentRequest(expected_version=2, contractor_id=crew, due_date=due()),
        )
    gate = Barrier(2)
    key = uuid4()

    def send(request_id):
        with Session(test_engine) as db:
            db.execute(text("SET LOCAL statement_timeout = '10s'"))
            cached = db.get(Defect, defect_id)
            assert cached.version == 3
            gate.wait(timeout=10)
            try:
                return submit_repair(
                    db,
                    defect_id,
                    crew,
                    request_id,
                    3,
                    None,
                    [InspectionImage(BytesIO(png()), "image/png", "identical")],
                )
            except HTTPException as exc:
                assert exc.status_code == 409
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(send, [key, key if replay else uuid4()]))
    if replay:
        assert results[0] is not None and results[0] == results[1]
    else:
        assert results.count(None) == 1
    with Session(test_engine) as db:
        attempt = db.scalars(
            select(RepairSubmission).where(RepairSubmission.defect_id == defect_id)
        ).one()
        assert [
            e.submission_id
            for e in get_history(db, defect_id)
            if e.new_status == "Repair submitted"
        ] == [attempt.id]
        assert bucket.writes == 1
