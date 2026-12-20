import base64
import json
from datetime import timedelta
from io import BytesIO
from uuid import UUID, uuid4

import httpx
import pytest
from openai import OpenAI
from PIL import Image, PngImagePlugin
from sqlalchemy import select

from app.core.config import get_settings
from app.models.ai_suggestion import AISuggestion
from app.models.defect import Defect
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.services import ai_observations, defect_suggestions
from app.services.audit import get_history

GENERATED = {
    "observations": "A line is visible in the plaster.",
    "suggested_category": "Finish",
    "draft_description": "Possible plaster crack. Confirm on site.",
}


GENERATED_JSON = json.dumps(GENERATED)


@pytest.fixture
def draft(inspection, register_draft, client):
    project, _, area, csrf = inspection
    headers = {"X-CSRF-Token": csrf, "X-Request-ID": str(uuid4())}
    path = f"/projects/{project.id}/defects"
    response = register_draft(
        path, {"area_id": str(area.id), "description": "Manual description"}, headers
    )
    assert response.status_code == 201
    path += "/" + response.json()["id"]
    photo = client.get(path + "/photos").json()[0]["id"]
    return (
        path,
        {"photo_id": photo, "expected_version": 1},
        {**headers, "X-Request-ID": str(uuid4())},
    )


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "test-only")
    defect_suggestions.limiter.reset()
    calls = []

    def install(content=GENERATED_JSON, during=None, *, choices=None):
        def respond(request):
            calls.append(json.loads(request.content))
            if during:
                during()
            if isinstance(content, httpx.Response):
                return content
            if isinstance(content, Exception):
                raise content
            return httpx.Response(
                200,
                json={
                    "id": "test",
                    "object": "chat.completion",
                    "model": "test",
                    "created": 1,
                    "choices": choices
                    if choices is not None
                    else [
                        {
                            "index": 0,
                            "finish_reason": "stop",
                            "message": {"role": "assistant", "content": content},
                        }
                    ],
                },
            )

        def create(**kwargs):
            assert kwargs["timeout"] <= 20 and kwargs["max_retries"] == 0
            return OpenAI(
                **kwargs,
                http_client=httpx.Client(transport=httpx.MockTransport(respond)),
            )

        monkeypatch.setattr(ai_observations, "OpenAI", create)
        return calls

    return install


def test_generate_replay_modify_accept_and_discard(
    client, draft, provider, db_session, bucket
):
    calls = provider()
    path, payload, headers = draft
    original = client.get(path).json()
    url = path + "/suggestions"
    response = client.post(url, json=payload, headers=headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result == {**GENERATED, "id": result["id"]}
    assert client.post(url, json=payload, headers=headers).json() == result
    assert client.get(path).json() == original
    assert len(calls) == 1
    assert calls[0]["store"] is False
    assert calls[0]["model"] == get_settings().openai_model
    originals = dict(bucket.objects)
    text, photo = calls[0]["messages"][1]["content"]
    assert json.loads(text["text"]) == {"saved_description": "Manual description"}
    assert (
        photo["image_url"]["url"]
        == "data:image/png;base64,"
        + base64.b64encode(next(iter(bucket.objects.values()))).decode()
    )
    review = url + "/" + result["id"]
    assert (
        client.patch(review, json={"decision": "rejected"}, headers=headers).json()
        == original
    )
    assert db_session.get(AISuggestion, UUID(result["id"])).state == "rejected"

    result = client.post(
        url, json=payload, headers={**headers, "X-Request-ID": str(uuid4())}
    ).json()
    review = url + "/" + result["id"]
    accept = {"decision": "accepted", "description": "Engineer-confirmed wording"}
    saved = client.patch(review, json=accept, headers=headers).json()
    assert saved == {**original, "description": accept["description"], "version": 2}
    assert client.patch(review, json=accept, headers=headers).json() == saved
    assert client.get(path).json() == saved
    assert bucket.objects == originals
    assert [
        event.new_status for event in get_history(db_session, UUID(original["id"]))
    ] == ["Draft"]


@pytest.mark.parametrize(
    "failure",
    [
        "not JSON",
        json.dumps({"observations": "Missing text"}),
        httpx.ReadTimeout("test timeout"),
        httpx.Response(500, json={"error": {"message": "private provider detail"}}),
        json.dumps({**GENERATED, "status": "Approved"}),
        json.dumps({**GENERATED, "draft_description": "  "}),
    ],
)
def test_failure_preserves_manual_editing(client, draft, provider, db_session, failure):
    calls = provider(failure)
    path, payload, headers = draft
    response = client.post(path + "/suggestions", json=payload, headers=headers)
    assert response.status_code == 503 and "manually" in response.json()["detail"]
    assert "private provider detail" not in response.text
    assert (
        client.post(path + "/suggestions", json=payload, headers=headers).status_code
        == 503
    )
    assert len(calls) == 1
    assert db_session.scalar(select(AISuggestion.state)) == "failed"
    assert client.get(path).json()["version"] == 1
    edited = client.patch(
        path,
        json={"expected_version": 1, "description": "Manual after failure"},
        headers=headers,
    )
    assert edited.status_code == 200 and edited.json()["status"] == "Draft"


def test_disabled_and_permission_checks(
    client, draft, provider, inspection, db_session, monkeypatch
):
    calls = provider()
    path, payload, headers = draft
    url = path + "/suggestions"
    project, member, _, _ = inspection
    assert (
        client.post(
            url, json=payload, headers={"X-Request-ID": str(uuid4())}
        ).status_code
        == 403
    )
    assert (
        client.post(
            url, json={**payload, "photo_id": str(uuid4())}, headers=headers
        ).status_code
        == 404
    )
    other_photo = client.get(path + "/photos").json()[0]["id"]
    assert (
        client.post(
            url.replace(path.split("/")[-1], str(uuid4())),
            json={**payload, "photo_id": other_photo},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            url, json={**payload, "expected_version": 2}, headers=headers
        ).status_code
        == 409
    )
    project.status = "archived"
    db_session.commit()
    assert client.post(url, json=payload, headers=headers).status_code == 409
    project.status = "active"
    member.role = "contractor"
    db_session.commit()
    assert client.post(url, json=payload, headers=headers).status_code == 403
    assert (
        client.patch(
            url + "/" + str(uuid4()),
            json={"decision": "accepted", "description": "x"},
            headers=headers,
        ).status_code
        == 403
    )
    member.active = False
    db_session.commit()
    assert client.post(url, json=payload, headers=headers).status_code == 404
    member.active = True
    member.role = "engineer"
    db_session.commit()
    monkeypatch.setattr(get_settings(), "openai_api_key", "")
    assert client.post(url, json=payload, headers=headers).status_code == 503
    client.cookies.clear()
    assert client.post(url, json=payload, headers=headers).status_code == 401
    assert not calls


def test_changed_draft_during_generation(client, draft, db_session, provider):
    path, payload, headers = draft

    def edit():
        defect = db_session.get(Defect, UUID(path.split("/")[-1]))
        defect.version += 1
        defect.description = "Another engineer's manual edit"
        db_session.commit()

    provider(during=edit)
    response = client.post(path + "/suggestions", json=payload, headers=headers)
    assert response.status_code == 409
    assert db_session.scalar(select(AISuggestion.state)) == "failed"
    assert client.get(path).json()["description"] == "Another engineer's manual edit"


def test_stale_or_approved_cannot_accept(client, draft, provider, db_session):
    provider()
    path, payload, headers = draft
    url = path + "/suggestions"
    suggestion = client.post(url, json=payload, headers=headers).json()["id"]
    defect = db_session.get(Defect, UUID(path.split("/")[-1]))
    for status in ("Draft", "Approved"):
        defect.version += 1
        defect.status = status
        db_session.commit()
        assert (
            client.patch(
                url + "/" + suggestion,
                json={"decision": "accepted", "description": "old"},
                headers=headers,
            ).status_code
            == 409
        )
    assert (
        client.post(
            url, json={**payload, "expected_version": defect.version}, headers=headers
        ).status_code
        == 409
    )
    assert client.get(path).json()["description"] == "Manual description"


def test_foreign_photo_and_unavailable_storage(
    client, draft, inspection, register_draft, provider, db_session, monkeypatch
):
    calls = provider()
    project, _, area, token = inspection
    path, payload, headers = draft
    collection = f"/projects/{project.id}/defects"
    second = register_draft(
        collection,
        {"area_id": str(area.id), "description": "Other draft"},
        {"X-CSRF-Token": token, "X-Request-ID": str(uuid4())},
    ).json()
    foreign = client.get(f"{collection}/{second['id']}/photos").json()[0]["id"]
    assert (
        client.post(
            path + "/suggestions",
            json={**payload, "photo_id": foreign},
            headers=headers,
        ).status_code
        == 404
    )

    def unavailable():
        raise OSError("Storage read timed out")

    monkeypatch.setattr(ai_observations, "get_photo_storage", unavailable)
    assert (
        client.post(path + "/suggestions", json=payload, headers=headers).status_code
        == 503
    )
    assert db_session.scalar(select(AISuggestion.state)) == "failed"
    assert not calls
    assert client.get(path).json()["description"] == "Manual description"


def test_revocation_before_provider_returns(
    client, draft, inspection, db_session, provider
):
    path, payload, headers = draft
    _, member, _, _ = inspection

    def revoke():
        member.active = False
        db_session.commit()

    provider(during=revoke)
    response = client.post(path + "/suggestions", json=payload, headers=headers)
    assert response.status_code == 404
    failed = db_session.scalar(select(AISuggestion))
    assert failed.state == "failed" and failed.draft_description is None


def test_stored_photo_is_sanitized_before_generation(client, draft, provider, bucket):
    calls = provider()
    path, data, headers = draft
    key = next(iter(bucket.objects))
    # Simulate an older object written before metadata stripping on upload.
    info = PngImagePlugin.PngInfo()
    info.add_text("Location", "private coordinates")
    with Image.new("RGB", (3, 2), "blue") as image, BytesIO() as out:
        image.save(out, format="PNG", pnginfo=info)
        original = out.getvalue()
    bucket.objects[key] = original
    result = client.post(path + "/suggestions", json=data, headers=headers)
    assert result.status_code == 200
    url = calls[0]["messages"][1]["content"][1]["image_url"]["url"]
    sent = base64.b64decode(url.split(",")[1])
    assert b"private coordinates" not in sent
    with Image.open(BytesIO(sent)) as decoded:
        assert decoded.size == (3, 2)
        assert decoded.getpixel((0, 0)) == (0, 0, 255)
    assert key not in json.dumps(calls)
    assert bucket.objects[key] == original


def test_corrupt_photo_never_reaches_provider(client, draft, provider, bucket):
    calls = provider()
    path, data, headers = draft
    bucket.objects[next(iter(bucket.objects))] = b"private non-image content"
    result = client.post(path + "/suggestions", json=data, headers=headers)
    assert result.status_code == 503
    assert not calls
    assert client.get(path).json()["version"] == 1


@pytest.mark.parametrize("choices", [[None], [{"finish_reason": "length"}], []])
def test_invalid_completion_envelope(client, draft, provider, db_session, choices):
    provider(choices=choices)
    path, data, headers = draft
    result = client.post(path + "/suggestions", json=data, headers=headers)
    assert result.status_code == 503
    assert db_session.scalar(select(AISuggestion.state)) == "failed"
    assert client.get(path).json()["status"] == "Draft"


def test_pending_requests_cannot_duplicate_generation(
    client, draft, provider, inspection, db_session
):
    calls = provider()
    path, data, headers = draft
    _, member, _, _ = inspection
    pending = AISuggestion(
        requested_by=member.user_id,
        request_id=UUID(headers["X-Request-ID"]),
        defect_id=UUID(path.split("/")[-1]),
        photo_id=UUID(data["photo_id"]),
        draft_version=1,
        state="pending",
    )
    db_session.add(pending)
    db_session.commit()
    for request_id in (headers["X-Request-ID"], str(uuid4())):
        response = client.post(
            path + "/suggestions",
            json=data,
            headers={**headers, "X-Request-ID": request_id},
        )
        assert response.status_code == 409
    assert not calls
    pending.created_at -= timedelta(minutes=3)
    db_session.commit()
    assert (
        client.post(
            path + "/suggestions",
            json=data,
            headers={**headers, "X-Request-ID": str(uuid4())},
        ).status_code
        == 200
    )
    assert len(calls) == 1


def test_rate_limit_skips_replays_and_allows_manual_approval(client, draft, provider):
    calls = provider()
    path, data, headers = draft
    url = path + "/suggestions"
    for _ in range(5):
        headers = {**headers, "X-Request-ID": str(uuid4())}
        result = client.post(url, json=data, headers=headers)
        assert result.status_code == 200
    assert client.post(url, json=data, headers=headers).json() == result.json()
    changed = {**data, "photo_id": str(uuid4())}
    assert client.post(url, json=changed, headers=headers).status_code == 409
    limited = client.post(
        url, json=data, headers={**headers, "X-Request-ID": str(uuid4())}
    )
    assert limited.status_code == 429
    assert 0 < int(limited.headers["Retry-After"]) <= 60
    assert len(calls) == 5
    defect = client.get(path).json()
    approval = client.post(
        f"/defects/{defect['id']}/approval",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={"expected_version": 1, "description": "Manually reviewed"},
    )
    assert approval.status_code == 200
    assert approval.json()["data"]["status"] == "Approved"


def test_cross_project_and_review_permissions(
    client, draft, inspection, db_session, provider
):
    calls = provider()
    path, data, headers = draft
    project, member, _, _ = inspection
    other = Project(name="Separate site", created_by=member.user_id)
    db_session.add(other)
    db_session.flush()
    db_session.add(
        ProjectMember(project_id=other.id, user_id=member.user_id, role="engineer")
    )
    db_session.commit()
    url = path + "/suggestions"
    wrong = url.replace(str(project.id), str(other.id))
    assert client.post(wrong, json=data, headers=headers).status_code == 404
    assert (
        client.post(url, json={"expected_version": 1}, headers=headers).status_code
        == 422
    )
    assert not calls
    suggestion = client.post(url, json=data, headers=headers).json()["id"]
    review = url + "/" + suggestion
    accept = {"decision": "accepted", "description": "Checked"}
    assert client.patch(review, json=accept).status_code == 403
    assert (
        client.patch(wrong + "/" + suggestion, json=accept, headers=headers).status_code
        == 404
    )
    assert (
        client.patch(
            review, json={**accept, "status": "Approved"}, headers=headers
        ).status_code
        == 422
    )
    assert (
        client.patch(review, json={"decision": "rejected"}, headers=headers).status_code
        == 200
    )
    assert client.patch(review, json=accept, headers=headers).status_code == 409
    assert client.get(path).json()["version"] == 1


def test_other_project_engineer_cannot_review_private_suggestion(
    client, draft, inspection, db_session, provider, test_user
):
    from app.models.user import User

    provider()
    path, data, headers = draft
    project, member, _, _ = inspection
    url = path + "/suggestions"
    suggestion = client.post(url, json=data, headers=headers).json()["id"]
    peer = User(
        email="peer@example.com",
        full_name="Project colleague",
        password_hash=db_session.get(User, member.user_id).password_hash,
    )
    db_session.add(peer)
    db_session.flush()
    db_session.add(
        ProjectMember(project_id=project.id, user_id=peer.id, role="engineer")
    )
    db_session.commit()
    client.cookies.clear()
    login = client.post(
        "/auth/login", json={"email": peer.email, "password": test_user["password"]}
    )
    assert login.status_code == 200
    for body in (
        {"decision": "accepted", "description": "Unreviewed"},
        {"decision": "rejected"},
    ):
        response = client.patch(
            url + "/" + suggestion,
            json=body,
            headers={"X-CSRF-Token": login.headers["X-CSRF-Token"]},
        )
        assert response.status_code == 404
    assert client.get(path).json()["version"] == 1
    assert db_session.get(AISuggestion, UUID(suggestion)).state == "ready"
