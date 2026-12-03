import os

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limiter import login_rate_limiter
from app.core.security import hash_password
from app.main import app
from app.models.user import User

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
def reset_login_rate_limiter():
    login_rate_limiter.reset()

    try:
        yield
    finally:
        login_rate_limiter.reset()
