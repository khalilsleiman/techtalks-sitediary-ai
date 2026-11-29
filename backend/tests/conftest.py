import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.core.db import get_engine
from app.main import app
from app.seed import run as seed


@pytest.fixture(scope="session")
def db_schema():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Set TEST_DATABASE_URL to a PostgreSQL test database that allows creating a schema.")
    url = make_url(url)
    schema = "project_area_test_" + uuid4().hex
    master = create_engine(url)
    with master.begin() as conn:
        conn.exec_driver_sql("CREATE SCHEMA " + schema)
    previous = os.environ.get("DATABASE_URL")
    isolated = url.update_query_dict({"options": "-csearch_path=" + schema})
    os.environ["DATABASE_URL"] = isolated.render_as_string(hide_password=False)
    get_engine.cache_clear()
    try:
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        yield
    finally:
        get_engine().dispose()
        get_engine.cache_clear()
        with master.begin() as conn:
            conn.exec_driver_sql("DROP SCHEMA " + schema + " CASCADE")
        master.dispose()
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous


@pytest.fixture(autouse=True)
def reset(db_schema, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("DEMO_PASSWORD", "synthetic-test-password")
    with get_engine().begin() as conn:
        conn.exec_driver_sql(
            "TRUNCATE users, sessions, projects, project_members, site_areas, request_receipts"
        )
    seed()
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    with TestClient(app) as guest:
        yield guest


@pytest.fixture
def signin():
    clients = []

    def login(name):
        client = TestClient(app)
        result = client.post(
            "/auth/login", json={"email": name + "@example.test", "password": os.environ["DEMO_PASSWORD"]}
        )
        assert result.status_code == 200, result.text
        client.headers["X-CSRF-Token"] = client.cookies["site_project_csrf"]
        clients.append(client)
        return client

    yield login
    for client in clients:
        client.close()
