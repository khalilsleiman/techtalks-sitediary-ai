from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.membership_event import MembershipEvent
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.request_receipt import RequestReceipt
from app.models.site_area import SiteArea
from app.models.user import User
from app.schemas.project import ProjectCreate
from app.schemas.site_area import SiteAreaCreate
from app.services.project_service import create_project
from app.services.site_area_service import create_site_area


def create_concurrency_user(test_engine):
    """Create a committed user visible to independent sessions."""

    with Session(test_engine) as db:
        user = User(
            email=f"concurrency-{uuid4().hex}@example.com",
            full_name="Concurrency Test Engineer",
            password_hash=hash_password("ConcurrencyTest123!"),
            is_active=True,
            can_create_projects=True,
        )

        db.add(user)
        db.flush()

        user_id = user.id

        db.commit()

        return user_id


def cleanup_concurrency_user(test_engine, user_id):
    """Remove only records belonging to this test user."""

    with Session(test_engine) as db:
        project_ids = select(Project.id).where(Project.created_by == user_id)

        db.execute(delete(RequestReceipt).where(RequestReceipt.actor_id == user_id))

        db.execute(
            delete(MembershipEvent).where(MembershipEvent.project_id.in_(project_ids))
        )
        db.execute(delete(SiteArea).where(SiteArea.project_id.in_(project_ids)))

        db.execute(
            delete(ProjectMember).where(ProjectMember.project_id.in_(project_ids))
        )

        db.execute(delete(Project).where(Project.created_by == user_id))

        db.execute(delete(User).where(User.id == user_id))

        db.commit()


def test_concurrent_project_creation(test_engine):
    user_id = create_concurrency_user(test_engine)
    request_id = uuid4()
    barrier = Barrier(2)

    def worker():
        with Session(
            test_engine,
            expire_on_commit=False,
        ) as db:
            db.execute(text("SET LOCAL statement_timeout = '10s'"))

            user = db.get(User, user_id)

            barrier.wait(timeout=10)

            result = create_project(
                db=db,
                user=user,
                data=ProjectCreate(name="Concurrent Project"),
                request_id=request_id,
            )

            return result.model_dump(mode="json")

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(worker)
            second = executor.submit(worker)

            first_result = first.result(timeout=20)
            second_result = second.result(timeout=20)

        assert first_result == second_result

        with Session(test_engine) as db:
            project_count = db.scalar(
                select(func.count())
                .select_from(Project)
                .where(Project.created_by == user_id)
            )

            membership_count = db.scalar(
                select(func.count())
                .select_from(ProjectMember)
                .where(ProjectMember.user_id == user_id)
            )

            receipt_count = db.scalar(
                select(func.count())
                .select_from(RequestReceipt)
                .where(
                    RequestReceipt.actor_id == user_id,
                    RequestReceipt.request_id == request_id,
                )
            )

            assert project_count == 1
            assert membership_count == 1
            assert receipt_count == 1

    finally:
        cleanup_concurrency_user(test_engine, user_id)


def test_concurrent_site_area_creation(test_engine):
    user_id = create_concurrency_user(test_engine)
    request_id = uuid4()
    barrier = Barrier(2)

    try:
        with Session(
            test_engine,
            expire_on_commit=False,
        ) as db:
            user = db.get(User, user_id)

            project = create_project(
                db=db,
                user=user,
                data=ProjectCreate(name="Concurrent Area Project"),
                request_id=uuid4(),
            )

            project_id = project.project.id

        def worker():
            with Session(
                test_engine,
                expire_on_commit=False,
            ) as db:
                db.execute(text("SET LOCAL statement_timeout = '10s'"))

                user = db.get(User, user_id)

                barrier.wait(timeout=10)

                result = create_site_area(
                    db=db,
                    user=user,
                    project_id=project_id,
                    data=SiteAreaCreate(
                        building="Concurrent Building",
                        floor="Floor 1",
                        room="Room 101",
                        grid_line="A-1",
                    ),
                    request_id=request_id,
                )

                return result.model_dump(mode="json")

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(worker)
            second = executor.submit(worker)

            first_result = first.result(timeout=20)
            second_result = second.result(timeout=20)

        assert first_result == second_result

        with Session(test_engine) as db:
            area_count = db.scalar(
                select(func.count())
                .select_from(SiteArea)
                .where(SiteArea.project_id == project_id)
            )

            receipt_count = db.scalar(
                select(func.count())
                .select_from(RequestReceipt)
                .where(
                    RequestReceipt.actor_id == user_id,
                    RequestReceipt.request_id == request_id,
                )
            )

            assert area_count == 1
            assert receipt_count == 1

    finally:
        cleanup_concurrency_user(test_engine, user_id)
