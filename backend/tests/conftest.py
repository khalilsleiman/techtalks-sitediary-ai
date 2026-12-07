import os
from io import BytesIO
from uuid import UUID

import pytest
from botocore.exceptions import EndpointConnectionError
from botocore.response import StreamingBody
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limiter import login_rate_limiter, upload_rate_limiter
from app.core.security import hash_password
from app.main import app
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.site_area import SiteArea
from app.models.user import User
from app.services import photo_storage

load_dotenv()


@pytest.fixture(scope="session")
def test_engine():
    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        raise RuntimeError("TEST_DATABASE_URL is not configured.")

    url = make_url(database_url)

    if url.database != "sitediary_test":
        raise RuntimeError("Tests must use the sitediary_test database.")

    if url.get_backend_name() != "postgresql":
        raise RuntimeError("Tests require a PostgreSQL database.")

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
    )

    try:
        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if database_name != "sitediary_test":
                raise RuntimeError("Unsafe testing database connection.")

        yield engine

    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session

    finally:
        session.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()


@pytest.fixture
def client(db_session):

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(
            app,
            base_url="https://testserver",
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def test_user(db_session):
    password = "TestEngineer123!"

    user = User(
        email="test.engineer@example.com",
        full_name="Test Engineer",
        password_hash=hash_password(password),
        is_active=True,
        can_create_projects=True,
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    return {
        "id": str(user.id),
        "email": user.email,
        "password": password,
        "full_name": user.full_name,
    }


@pytest.fixture(autouse=True)
def reset_rate_limiters():
    login_rate_limiter.reset()
    upload_rate_limiter.reset()
    yield
    login_rate_limiter.reset()
    upload_rate_limiter.reset()


@pytest.fixture
def inspection(client, test_user, db_session):
    user_id = UUID(test_user["id"])
    project = Project(name="Block A inspection", created_by=user_id)
    db_session.add(project)
    db_session.flush()
    member = ProjectMember(project_id=project.id, user_id=user_id, role="engineer")
    area = SiteArea(project_id=project.id, building="East block")
    db_session.add_all([member, area])
    db_session.commit()
    login = client.post(
        "/auth/login",
        json={"email": test_user["email"], "password": test_user["password"]},
    )
    assert login.status_code == 200
    return project, member, area, login.headers["X-CSRF-Token"]


class InspectionBucket:
    def __init__(self):
        self.objects = {}
        self.writes = 0
        self.fail_at = None
        self.reads = 0

    def put_object(self, *, Bucket, Key, ContentType, Body):
        assert Bucket == "inspection-test"
        self.objects[Key] = Body.read()
        self.writes += 1
        if self.writes == self.fail_at:
            # R2 may already have the object when a response is lost.
            raise EndpointConnectionError(endpoint_url="test")

    def get_object(self, *, Bucket, Key):
        self.reads += 1
        data = self.objects[Key]
        return {"Body": StreamingBody(BytesIO(data), len(data))}

    def delete_object(self, *, Bucket, Key):
        self.objects.pop(Key, None)


@pytest.fixture
def bucket(monkeypatch):
    fake = InspectionBucket()
    settings = get_settings()
    for field, value in {
        "r2_account_id": "testing",
        "r2_bucket_name": "inspection-test",
        "r2_access_key_id": "test",
        "r2_secret_access_key": "test",
    }.items():
        monkeypatch.setattr(settings, field, value)
    monkeypatch.setattr(photo_storage.boto3, "client", lambda *args, **kwargs: fake)
    photo_storage.get_photo_storage.cache_clear()
    yield fake
    photo_storage.get_photo_storage.cache_clear()


@pytest.fixture
def register_draft(client, bucket):
    with Image.new("RGB", (4, 4)) as image, BytesIO() as out:
        image.save(out, format="PNG")
        file = ("inspection.png", out.getvalue(), "image/png")

    def post(route, fields, headers):
        return client.post(route, data=fields, files={"photos": file}, headers=headers)

    return post
