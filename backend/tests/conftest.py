"""Test setup: in-memory SQLite database and the seed users from TDD section 9.

Run with:  pytest
"""

import os

# Must be set before the app is imported.
os.environ.setdefault("DATABASE_URL", "sqlite://")

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import pytest
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import hash_token
from app.database import get_db
from app.models import (
    Base,
    Defect,
    DefectAssignment,
    DefectStatusHistory,
    Photo,
    Project,
    ProjectMember,
    SiteArea,
    User,
    UserSession,
)
from tests.helpers import CSRF_TOKEN


@dataclass
class Seed:
    project_a: Project
    project_b: Project
    area_a: SiteArea
    users: dict[str, User]


@pytest.fixture()
def db() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()

    def override_get_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield session
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()


def _add_user(db: Session, name: str) -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"{name}@example.com",
        full_name=name,
        password_hash="not-used-in-tests",
        is_active=True,
    )
    db.add(user)
    db.add(
        UserSession(
            id=uuid.uuid4(),
            user_id=user.id,
            token_hash=hash_token(f"token-{name}"),
            csrf_token_hash=hash_token(CSRF_TOKEN),
            expires_at=datetime.now(UTC) + timedelta(hours=8),
        )
    )
    return user


@pytest.fixture()
def seed(db: Session) -> Seed:
    names = ["engineer1", "engineer2", "contractor1", "contractor2", "contractor_b", "engineer_b"]
    users = {n: _add_user(db, n) for n in names}

    project_a = Project(id=uuid.uuid4(), name="Test Project A", created_by=users["engineer1"].id)
    project_b = Project(id=uuid.uuid4(), name="Test Project B", created_by=users["engineer_b"].id)
    db.add_all([project_a, project_b])
    db.flush()

    members = [
        (project_a, "engineer1", "engineer"),
        (project_a, "engineer2", "engineer"),
        (project_a, "contractor1", "contractor"),
        (project_a, "contractor2", "contractor"),
        (project_b, "engineer_b", "engineer"),
        (project_b, "contractor_b", "contractor"),
    ]
    for project, name, role in members:
        db.add(ProjectMember(project_id=project.id, user_id=users[name].id, role=role, active=True))

    area_a = SiteArea(
        id=uuid.uuid4(), project_id=project_a.id, building="Block A", floor="Floor 3", room="Apt 3B / Bedroom"
    )
    db.add(area_a)
    db.commit()
    return Seed(project_a=project_a, project_b=project_b, area_a=area_a, users=users)


_counter = {"n": 0}


@pytest.fixture()
def make_defect(db: Session, seed: Seed) -> Callable[..., Defect]:
    """Create a defect in Project A with a valid history for the given status."""

    def _make(status: str = "Approved", contractor: str | None = None, with_photo: bool = True) -> Defect:
        _counter["n"] += 1
        engineer = seed.users["engineer1"]
        defect = Defect(
            id=uuid.uuid4(),
            project_id=seed.project_a.id,
            reference_code=f"DEF-{_counter['n']:04d}",
            area_id=seed.area_a.id,
            created_by=engineer.id,
            description="Diagonal plaster crack, about 40 cm, at the top-right corner of the bedroom window.",
            status=status,
            version=2 if status != "Draft" else 1,
        )
        db.add(defect)
        db.flush()
        db.add(DefectStatusHistory(defect_id=defect.id, sequence_no=1, previous_status=None,
                                   new_status="Draft", actor_id=engineer.id))
        if status != "Draft":
            db.add(DefectStatusHistory(defect_id=defect.id, sequence_no=2, previous_status="Draft",
                                       new_status="Approved", actor_id=engineer.id))
        if contractor is not None:
            db.add(DefectAssignment(
                project_id=seed.project_a.id,
                defect_id=defect.id,
                contractor_id=seed.users[contractor].id,
                assigned_by=engineer.id,
                due_date=date.today() + timedelta(days=7),
            ))
        if with_photo:
            db.add(Photo(defect_id=defect.id, storage_key=f"originals/{defect.id}.jpg",
                         media_type="image/jpeg", uploaded_by=engineer.id))
        db.commit()
        return defect

    return _make


@pytest.fixture()
def client_for(db: Session, seed: Seed) -> Callable[[str], TestClient]:
    """A TestClient signed in as the named seed user."""

    def _client(name: str) -> TestClient:
        return TestClient(app, cookies={"sitediary_session": f"token-{name}"})

    return _client

