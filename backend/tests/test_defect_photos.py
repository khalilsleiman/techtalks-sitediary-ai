from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from PIL import Image
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core import dependencies
from app.models.defect import Defect
from app.models.defect_status_history import DefectStatusHistory
from app.models.photo import Photo
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.session import UserSession
from app.schemas.defect import DefectDetails
from app.services.audit import record_transition
from app.services.idempotency_service import generate_payload_hash
from app.services.workflow import DefectStatus, ProjectRole


def image_bytes(fmt="JPEG", color="red"):
    with BytesIO() as out, Image.new("RGB", (40, 24), color) as im:
        exif = Image.Exif()
        exif[274] = 6  # rotate by 90 degrees
        exif[270] = "private camera description"
        im.save(out, fmt, exif=exif)
        return out.getvalue()


def file_part(data, media_type="image/jpeg"):
    return ("photos", ("inspection", data, media_type))


@pytest.fixture
def draft(inspection):
    project, _, area, token = inspection
    return (
        f"/projects/{project.id}/defects",
        {"description": "Crack above the window", "area_id": str(area.id)},
        {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())},
    )


def test_registration_requires_original(client, draft, db_session, bucket):
    route, fields, headers = draft
    text_parts = {name: (None, value) for name, value in fields.items()}
    for body in ({"json": fields}, {"files": text_parts}):
        response = client.post(route, headers=headers, **body)
        assert response.status_code == 422
        assert "at least one inspection photograph" in response.json()["detail"]
    assert bucket.writes == 0
    for model in (Defect, Photo, DefectStatusHistory, RequestReceipt):
        assert db_session.scalar(select(func.count()).select_from(model)) == 0


def test_existing_text_only_draft_and_receipt(
    client, draft, db_session, inspection, bucket
):
    route, fields, headers = draft
    project, member, area, _ = inspection
    legacy = Defect(
        reference_code="SDA-DEF-100000",
        description=fields["description"],
        project_id=project.id,
        area_id=area.id,
        created_by=member.user_id,
    )
    db_session.add(legacy)
    db_session.flush()
    previous = DefectDetails.model_validate(legacy).model_dump(mode="json")
    db_session.add(
        RequestReceipt(
            actor_id=member.user_id,
            request_id=UUID(headers["X-Request-ID"]),
            payload_hash=generate_payload_hash(
                "register_or_edit_defect",
                {"project": str(project.id), "defect": None, **fields},
            ),
            result=previous,
        )
    )
    db_session.commit()

    retried = client.post(route, json=fields, headers=headers)
    assert retried.status_code == 201
    assert retried.json() == previous
    record = f"{route}/{legacy.id}"
    assert client.get(record + "/photos").json() == []
    edited = client.patch(
        record,
        data={"expected_version": "1"},
        files=[file_part(image_bytes())],
        headers={**headers, "X-Request-ID": str(uuid4())},
    )
    assert edited.status_code == 200
    assert edited.json()["version"] == 2
    assert len(client.get(record + "/photos").json()) == bucket.writes == 1


def test_originals_survive_edit_retry_and_approval(
    client, db_session, inspection, draft, bucket
):
    route, fields, headers = draft
    project, member, _, _ = inspection
    files = [file_part(image_bytes())]
    created = client.post(route, data=fields, files=files, headers=headers)
    assert created.status_code == 201, created.text
    record = f"{route}/{created.json()['id']}"
    assert created.json()["version"] == 1
    assert (
        client.post(route, data=fields, files=files, headers=headers).json()
        == created.json()
    )
    changed = [file_part(image_bytes(color="black"))]
    assert (
        client.post(route, data=fields, files=changed, headers=headers).status_code
        == 409
    )
    assert bucket.writes == 1

    photos = client.get(record + "/photos").json()
    assert len(photos) == 1
    original = photos[0]
    assert original["defect_id"] == created.json()["id"]
    assert original["uploaded_by"] == str(member.user_id)
    assert "storage_key" not in original
    preview_url = record + "/photos/" + original["id"]
    preview = client.get(preview_url)
    canonical = f"/defects/{created.json()['id']}/photos/{original['id']}"
    assert client.get(canonical).content == preview.content
    assert preview.headers["content-type"] == "image/jpeg"
    assert "no-store" in preview.headers["cache-control"]
    assert preview.headers["x-content-type-options"] == "nosniff"
    with Image.open(BytesIO(preview.content)) as image:
        assert image.size == (24, 40)
        assert not image.getexif()

    updated_headers = {**headers, "X-Request-ID": str(uuid4())}
    edit = {"expected_version": "1"}
    second = [file_part(image_bytes("PNG"), "image/png")]
    updated = client.patch(record, data=edit, files=second, headers=updated_headers)
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == 2
    assert (
        client.patch(record, data=edit, files=second, headers=updated_headers).json()
        == updated.json()
    )
    fresh = {**headers, "X-Request-ID": str(uuid4())}
    assert (
        client.patch(record, data=edit, files=second, headers=fresh).status_code == 409
    )
    assert len(client.get(record + "/photos").json()) == bucket.writes == 2
    stored = db_session.get(Defect, UUID(created.json()["id"]))
    record_transition(
        db_session, stored, DefectStatus.APPROVED, member.user_id, ProjectRole.ENGINEER
    )
    project.status = "archived"
    db_session.commit()
    assert client.get(preview_url).content == preview.content
    project.status = "active"
    db_session.commit()
    assert (
        client.patch(
            record, data={"expected_version": "3"}, files=second, headers=fresh
        ).status_code
        == 409
    )
    assert len(client.get(record + "/photos").json()) == 2


@pytest.mark.parametrize(
    ("files", "code"),
    [
        ([file_part(image_bytes(), "image/png")], 415),
        ([file_part(b"not an image")], 415),
        ([file_part(b"\xff\xd8short")], 422),
        ([file_part(image_bytes("PNG")[:-4], "image/png")], 422),
        ([file_part(image_bytes("PNG")[:-1] + b"\x00", "image/png")], 422),
        ([file_part(image_bytes()), file_part(image_bytes()[:-50])], 422),
        ([file_part(b"")], 422),
        ([file_part(image_bytes())] * 6, 413),
        ([file_part(b"x" * (10 * 1024 * 1024 + 1))], 413),
    ],
)
def test_reject_invalid_files_before_any_write(
    client, draft, bucket, db_session, files, code
):
    route, fields, headers = draft
    response = client.post(route, data=fields, files=files, headers=headers)
    assert response.status_code == code, response.text
    assert db_session.scalar(select(func.count()).select_from(Defect)) == 0
    assert bucket.writes == 0


def test_pixel_limit_before_decode(client, draft, bucket, monkeypatch):
    from app.services import inspection_images

    monkeypatch.setattr(inspection_images, "MAX_PIXELS", 959)
    route, fields, headers = draft
    assert (
        client.post(
            route, data=fields, files=[file_part(image_bytes())], headers=headers
        ).status_code
        == 413
    )
    assert bucket.writes == 0


def test_incomplete_form_does_not_save_partial_batch(client, draft, bucket, db_session):
    import httpx

    route, fields, headers = draft
    full = httpx.Request(
        "POST", route, data=fields, files=[file_part(image_bytes())] * 2
    )
    truncated = full.read().rsplit(b"\r\n--", 1)[0]
    response = client.post(
        route,
        content=truncated,
        headers={**headers, "Content-Type": full.headers["Content-Type"]},
    )
    assert response.status_code == 422
    assert bucket.writes == 0
    assert db_session.scalar(select(func.count()).select_from(Defect)) == 0


def test_storage_failure_rolls_back_batch_and_retries(
    client, draft, bucket, db_session
):
    route, fields, headers = draft
    files = [file_part(image_bytes()), file_part(image_bytes(color="blue"))]
    bucket.fail_at = 2
    response = client.post(route, data=fields, files=files, headers=headers)
    assert response.status_code == 503
    assert not bucket.objects
    for model in (Defect, Photo, DefectStatusHistory):
        assert db_session.scalar(select(func.count()).select_from(model)) == 0

    created = client.post(route, data=fields, files=files, headers=headers)
    assert created.status_code == 201
    record = f"{route}/{created.json()['id']}"
    retained = dict(bucket.objects)
    bucket.fail_at = bucket.writes + 2
    failed_edit = client.patch(
        record,
        files=files,
        data={"expected_version": "1", "description": "New"},
        headers={**headers, "X-Request-ID": str(uuid4())},
    )
    assert failed_edit.status_code == 503
    assert client.get(record).json() == created.json()
    assert bucket.objects == retained
    assert len(client.get(record + "/photos").json()) == 2


def test_nested_access_and_revocation(client, draft, bucket, db_session, inspection):
    route, fields, headers = draft
    project, member, _, _ = inspection
    files = [file_part(image_bytes())]
    assert (
        client.post(
            route, data=fields, files=files, headers={"X-Request-ID": str(uuid4())}
        ).status_code
        == 403
    )
    created = client.post(route, data=fields, headers=headers, files=files).json()
    record = route + "/" + created["id"]
    photo = client.get(record + "/photos").json()[0]["id"]
    image_url = f"{record}/photos/{photo}"
    other = client.post(
        route,
        data=fields,
        files=files,
        headers={**headers, "X-Request-ID": str(uuid4())},
    ).json()
    assert client.get(f"{route}/{other['id']}/photos/{photo}").status_code == 404
    assert (
        client.get(image_url.replace(str(project.id), str(uuid4()))).status_code == 404
    )

    # Exercise the read contract of the separately deployed SDA-14 table.
    db_session.execute(
        text(
            "CREATE TEMPORARY TABLE defect_assignments "
            "(project_id uuid, defect_id uuid, contractor_id uuid, ended_at timestamptz)"
        )
    )
    member.role = "contractor"
    db_session.commit()
    assert client.get(image_url).status_code == 404
    canonical = f"/defects/{created['id']}/photos/{photo}"
    assert client.get(canonical).status_code == 404
    assert client.get(route).json() == []
    db_session.execute(
        text("INSERT INTO defect_assignments VALUES (:p, :d, :c, NULL)"),
        {"p": project.id, "d": created["id"], "c": member.user_id},
    )
    db_session.commit()
    assert [d["id"] for d in client.get(route).json()] == [created["id"]]
    assert client.get(image_url).status_code == 200
    assert client.get(canonical).status_code == 200
    assert (
        client.patch(
            record,
            data={"expected_version": "1"},
            files=files,
            headers={**headers, "X-Request-ID": str(uuid4())},
        ).status_code
        == 403
    )
    db_session.execute(text("UPDATE defect_assignments SET ended_at = now()"))
    db_session.commit()
    assert client.get(image_url).status_code == 404
    assert client.get(canonical).status_code == 404
    member.active = False
    db_session.commit()
    assert client.get(record + "/photos").status_code == 404
    assert client.get(image_url).status_code == 404
    client.cookies.clear()
    assert client.get(image_url).status_code == 401
    assert bucket.reads == 2


def test_photos_cannot_cross_authorized_projects(
    client, draft, inspection, db_session, bucket
):
    route, fields, headers = draft
    _, member, _, _ = inspection
    other = Project(name="Other site", created_by=member.user_id)
    db_session.add(other)
    db_session.flush()
    db_session.add(
        ProjectMember(project_id=other.id, user_id=member.user_id, role="engineer")
    )
    db_session.commit()
    files = [file_part(image_bytes())]
    created = client.post(route, data=fields, files=files, headers=headers).json()
    photo = client.get(f"{route}/{created['id']}/photos").json()[0]
    wrong = f"/projects/{other.id}/defects/{created['id']}"
    assert client.get(f"{wrong}/photos").status_code == 404
    assert client.get(f"{wrong}/photos/{photo['id']}").status_code == 404
    response = client.patch(
        wrong,
        data={"expected_version": "1"},
        files=files,
        headers={**headers, "X-Request-ID": str(uuid4())},
    )
    assert response.status_code == 404
    assert bucket.reads == 0
    assert bucket.writes == 1


def test_rejected_commit_discards_only_new_objects(
    client, draft, db_session, bucket, monkeypatch
):
    route, fields, headers = draft
    files = [file_part(image_bytes()), file_part(image_bytes("PNG"), "image/png")]
    created = client.post(route, data=fields, files=files, headers=headers).json()
    record = f"{route}/{created['id']}"
    originals = dict(bucket.objects)
    assert len(originals) == 2
    edit_headers = {**headers, "X-Request-ID": str(uuid4())}
    commit = db_session.commit

    def reject_photo_commit():
        # Authentication commits session activity before the draft transaction.
        if len(bucket.objects) > len(originals):
            raise IntegrityError("COMMIT", {}, Exception("deferred constraint"))
        commit()

    with monkeypatch.context() as patch:
        patch.setattr(db_session, "commit", reject_photo_commit)
        response = client.patch(
            record, data={"expected_version": "1"}, files=files, headers=edit_headers
        )
    assert response.status_code == 503
    assert bucket.objects == originals
    assert client.get(record).json() == created
    assert len(client.get(record + "/photos").json()) == 2
    retry = client.patch(
        record, data={"expected_version": "1"}, files=files, headers=edit_headers
    )
    assert retry.status_code == 200
    assert len(bucket.objects) == 4
    assert originals.items() <= bucket.objects.items()


def test_lost_commit_acknowledgement_preserves_photos_on_retry(
    client, draft, db_session, bucket, monkeypatch
):
    route, fields, headers = draft
    files = [file_part(image_bytes())]
    commit = db_session.commit

    def lose_acknowledgement():
        commit()
        if bucket.writes:
            raise OperationalError("COMMIT", {}, Exception("connection lost"))

    with monkeypatch.context() as patch:
        patch.setattr(db_session, "commit", lose_acknowledgement)
        first = client.post(route, data=fields, files=files, headers=headers)
    assert first.status_code == 503
    retry = client.post(route, data=fields, files=files, headers=headers)
    assert retry.status_code == 201
    assert client.get(route).json() == [retry.json()]
    assert len(bucket.objects) == bucket.writes == 1
    photo = db_session.scalars(select(Photo)).one()
    assert photo.storage_key in bucket.objects
    assert str(photo.defect_id) == retry.json()["id"]


def test_upload_shares_session_validation_and_refresh(
    client, draft, bucket, db_session
):
    route, fields, headers = draft
    session = db_session.scalar(select(UserSession))
    previous = datetime.now(UTC) - timedelta(minutes=10)
    session.created_at = previous
    session.last_seen_at = previous
    db_session.commit()
    # The route and multipart parser each need the same authenticated engineer.
    with (
        patch.object(
            dependencies, "get_active_session", wraps=dependencies.get_active_session
        ) as lookup,
        patch.object(
            dependencies,
            "refresh_session_activity",
            wraps=dependencies.refresh_session_activity,
        ) as refresh,
    ):
        response = client.post(
            route, data=fields, files=[file_part(image_bytes())], headers=headers
        )
    assert response.status_code == 201
    assert lookup.call_count == 1
    assert refresh.call_count == 1
    db_session.refresh(session)
    assert session.last_seen_at > previous


def test_cross_session_token_cannot_edit_or_append_photos(
    client, draft, test_user, db_session, bucket
):
    path, fields, initial_headers = draft
    first_token = initial_headers["X-CSRF-Token"]
    created = client.post(
        path, data=fields, files=[file_part(image_bytes())], headers=initial_headers
    ).json()
    record = f"{path}/{created['id']}"
    original = dict(bucket.objects)
    login = client.post(
        "/auth/login",
        json={"email": test_user["email"], "password": test_user["password"]},
    )
    assert login.status_code == 200
    assert login.headers["X-CSRF-Token"] != first_token
    headers = {**initial_headers, "X-Request-ID": str(uuid4())}
    result = client.patch(
        record,
        headers=headers,
        data={"expected_version": "1", "description": "Rejected edit"},
        files=[file_part(image_bytes(color="blue"))],
    )
    assert result.status_code == 403
    assert bucket.writes == 1 and bucket.objects == original
    assert len(db_session.scalars(select(Photo)).all()) == 1
    assert db_session.get(Defect, UUID(created["id"])).version == 1
    assert (
        db_session.scalar(
            select(RequestReceipt).where(
                RequestReceipt.request_id == UUID(headers["X-Request-ID"])
            )
        )
        is None
    )
    assert client.get(record).json() == created
