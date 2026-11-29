from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.core.db import get_engine
from app.seed import demo_id


def post(user, route, body, key=None):
    return user.post(route, json=body, headers={"Idempotency-Key": str(key or uuid4())})


A = demo_id("projectA")
B = demo_id("projectB")


def test_creation_details_and_first_membership(signin):
    user = signin("engineer1")
    response = post(user, "/projects", {"name": "  Beirut North  "})
    assert response.status_code == 201
    project = response.json()["data"]
    assert project["name"] == "Beirut North" and project["created_by"] == str(demo_id("engineer1"))
    assert project["created_at"] and project["status"] == "active" and project["role"] == "engineer"
    route = "/projects/" + project["id"]
    area = post(
        user, route + "/areas", {"building": "Block A", "floor": " 3 ", "room": "Bed 1", "grid_line": "A-3"}
    )
    assert area.status_code == 201
    location = area.json()["data"]
    assert location["project_id"] == project["id"] and location["label"] == "Block A / 3 / Bed 1 / A-3"
    assert user.get(route).json()["data"] == {**project, "areas": [location]}
    assert user.get(route + "/areas").json()["data"] == [location]
    assert project in user.get("/projects").json()["data"]
    assert signin("engineer2").get(route).status_code == 404


@pytest.mark.parametrize("role", ["contractor1", "engineer2", "engineer_b"])
def test_project_creation_requires_provisioned_permission(signin, role):
    assert post(signin(role), "/projects", {"name": "Project"}).status_code == 403


def test_account_can_create_first_project_without_existing_membership(signin):
    with get_engine().begin() as c:
        c.execute(text("DELETE FROM project_members WHERE user_id=:id"), {"id": demo_id("engineer1")})
    user = signin("engineer1")
    assert user.get("/projects").json()["data"] == []
    assert post(user, "/projects", {"name": "First"}).status_code == 201


def test_project_scoped_read_and_write(signin, client):
    engineer, contractor, outsider = [signin(x) for x in ("engineer2", "contractor1", "engineer_b")]
    path = f"/projects/{A}/areas"
    assert post(engineer, path, {"building": "Annex"}).status_code == 201
    assert contractor.get(path).json()["data"] == engineer.get(path).json()["data"]
    assert post(contractor, path, {"building": "Other"}).status_code == 403
    for route in [path, f"/projects/{A}"]:
        assert outsider.get(route).status_code == 404
        assert client.get(route).status_code == 401
    assert post(outsider, path, {"building": "Wrong project"}).status_code == 404
    assert {p["id"] for p in outsider.get("/projects").json()["data"]} == {str(B)}
    assert post(client, "/projects", {"name": "Attempt"}).status_code == 401
    assert post(client, path, {"building": "Attempt"}).status_code == 401


@pytest.mark.parametrize(
    "suffix,body",
    [
        ("", {}),
        ("", {"name": "  "}),
        ("", {"name": 11}),
        ("", {"name": "x", "can_create_projects": True}),
        ("", {"name": "x", "created_by": str(uuid4())}),
        ("", {"name": "a\0b"}),
        ("/areas", {}),
        ("/areas", {"building": "\t"}),
        ("/areas", {"building": "A", "floor": "  "}),
        ("/areas", {"building": "A", "project_id": str(B)}),
        ("/areas", {"building": "A", "room": 123}),
    ],
)
def test_invalid_fields(signin, suffix, body):
    route = "/projects" if not suffix else f"/projects/{A}/areas"
    user = signin("engineer1")
    before = user.get(route).json()
    assert post(user, route, body).status_code == 422
    assert user.get(route).json() == before


def test_archived_project_is_readable_and_revocation_applies_on_retry(signin):
    key = uuid4()
    user = signin("engineer1")
    route = f"/projects/{A}/areas"
    body = {"building": "Annex"}
    assert post(user, route, body, key).status_code == 201
    with get_engine().begin() as c:
        c.execute(text("UPDATE projects SET status='archived' WHERE id=:id"), {"id": A})
    assert user.get(route).status_code == 200
    assert post(user, route, body).status_code == 409
    with get_engine().begin() as c:
        c.execute(
            text("UPDATE project_members SET removed_at=now() WHERE user_id=:id AND project_id=:project"),
            {"id": demo_id("engineer1"), "project": A},
        )
    assert post(user, route, body, key).status_code == 404
    assert user.get(route).status_code == 404


@pytest.mark.parametrize(
    "route,body", [("/projects", {"name": "New project"}), (f"/projects/{A}/areas", {"building": "Wing"})]
)
def test_concurrent_retries(signin, route, body):
    clients = [signin("engineer1"), signin("engineer1")]
    key = uuid4()
    count = len(clients[0].get(route).json()["data"])
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda client: post(client, route, body, key), clients))
    assert all(r.status_code == 201 for r in results)
    assert results[0].json() == results[1].json()
    assert len(clients[0].get(route).json()["data"]) == count + 1
    assert post(clients[0], route, dict.fromkeys(body, "Different"), key).status_code == 409
    assert post(clients[0], route, body).json()["data"]["id"] != results[0].json()["data"]["id"]


def test_csrf_and_key(signin):
    user = signin("engineer1")
    assert user.post("/projects", json={"name": "Missing key"}).status_code == 400
    del user.headers["X-CSRF-Token"]
    assert post(user, "/projects", {"name": "Missing token"}).status_code == 403


def test_creator_membership_failure_rolls_back_project_and_receipt(signin):
    user = signin("engineer1")
    key = uuid4()
    with get_engine().begin() as conn:
        conn.exec_driver_sql("""
            CREATE FUNCTION project_test_fail() RETURNS trigger LANGUAGE plpgsql AS
            $$ BEGIN RAISE EXCEPTION 'simulated membership write failure'; END $$;
            CREATE TRIGGER project_test_fail BEFORE INSERT ON project_members
            FOR EACH ROW EXECUTE FUNCTION project_test_fail()
        """)
    from sqlalchemy.exc import DBAPIError

    try:
        with pytest.raises(DBAPIError):
            post(user, "/projects", {"name": "Must roll back"}, key)
        with get_engine().connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM projects WHERE name='Must roll back'")) == 0
            assert (
                conn.scalar(
                    text("SELECT count(*) FROM request_receipts WHERE request_id=:key"), {"key": key}
                )
                == 0
            )
    finally:
        with get_engine().begin() as conn:
            conn.exec_driver_sql(
                "DROP TRIGGER project_test_fail ON project_members; DROP FUNCTION project_test_fail()"
            )
    assert post(user, "/projects", {"name": "Must roll back"}, key).status_code == 201
