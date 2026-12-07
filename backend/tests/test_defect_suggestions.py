import base64
import json
from uuid import UUID, uuid4

import httpx
import pytest
from openai import OpenAI
from sqlalchemy import select

from app.core.config import get_settings
from app.models.ai_suggestion import AISuggestion
from app.models.defect import Defect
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

    def install(content=GENERATED_JSON, during=None):
        def respond(request):
            calls.append(json.loads(request.content))
            if during:
                during()
            if isinstance(content, Exception):
                raise content
            return httpx.Response(
                200,
                json={
                    "id": "test",
                    "object": "chat.completion",
                    "model": "test",
                    "created": 1,
                    "choices": [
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
    assert [
        event.new_status for event in get_history(db_session, UUID(original["id"]))
    ] == ["Draft"]


@pytest.mark.parametrize(
    "failure",
    [
        "not JSON",
        json.dumps({"observations": "Missing text"}),
        httpx.ReadTimeout("test timeout"),
    ],
)
def test_failure_preserves_manual_editing(client, draft, provider, db_session, failure):
    provider(failure)
    path, payload, headers = draft
    response = client.post(path + "/suggestions", json=payload, headers=headers)
    assert response.status_code == 503 and "manually" in response.json()["detail"]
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
