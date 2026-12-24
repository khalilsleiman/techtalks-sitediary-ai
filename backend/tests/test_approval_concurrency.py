"""Exercise real PostgreSQL locks with independent approval transactions."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.defect_status_history import DefectStatusHistory
from app.models.photo import Photo
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.repair_submission import RepairSubmission
from app.models.request_receipt import RequestReceipt
from app.models.site_area import SiteArea
from app.models.user import User
from app.schemas.defect import ApprovalRequest
from app.services.audit import get_history, record_creation
from app.services.defect_approval import approve_defect
from app.services.workflow import ProjectRole


@pytest.fixture
def committed_draft(test_engine):
    # Other connections cannot see the normal rollback-only fixture.
    with Session(test_engine) as db:
        actors = [uuid4(), uuid4()]
        for actor in actors:
            db.add(
                User(
                    id=actor,
                    email=f"{actor}@example.com",
                    full_name="Reviewer",
                    password_hash="unused",
                )
            )
        db.flush()
        project_id, area_id, defect_id = uuid4(), uuid4(), uuid4()
        db.add(Project(id=project_id, name="Approval race", created_by=actors[0]))
        db.flush()
        for actor in actors:
            db.add(ProjectMember(project_id=project_id, user_id=actor, role="engineer"))
        db.add(SiteArea(id=area_id, project_id=project_id, building="Test site"))
        db.flush()
        defect = Defect(
            id=defect_id,
            project_id=project_id,
            area_id=area_id,
            reference_code=str(defect_id),
            created_by=actors[0],
            description="Draft",
        )
        db.add(defect)
        db.flush()
        record_creation(db, defect, actors[0], ProjectRole.ENGINEER)
        db.add(
            Photo(
                defect_id=defect_id,
                uploaded_by=actors[0],
                media_type="image/png",
                storage_key=f"test/{defect_id}.png",
            )
        )
        db.commit()

    try:
        yield defect_id, actors
    finally:
        with Session(test_engine) as db, db.begin():
            db.execute(
                delete(RequestReceipt).where(RequestReceipt.actor_id.in_(actors))
            )
            db.execute(
                delete(DefectStatusHistory).where(
                    DefectStatusHistory.defect_id == defect_id
                )
            )
            db.execute(delete(Photo).where(Photo.defect_id == defect_id))
            for model in (RepairSubmission, DefectAssignment):
                db.execute(delete(model).where(model.defect_id == defect_id))
            db.execute(delete(Defect).where(Defect.id == defect_id))
            db.execute(
                delete(ProjectMember).where(ProjectMember.project_id == project_id)
            )
            db.execute(delete(SiteArea).where(SiteArea.id == area_id))
            db.execute(delete(Project).where(Project.id == project_id))
            db.execute(delete(User).where(User.id.in_(actors)))


@pytest.mark.parametrize("replay", [False, True], ids=["two-engineers", "same-request"])
def test_simultaneous_approvals(test_engine, committed_draft, replay):
    defect_id, actors = committed_draft
    keys = [uuid4(), uuid4()]
    barrier = Barrier(2)

    def approve(index):
        with Session(test_engine, expire_on_commit=False) as db:
            db.execute(text("SET LOCAL statement_timeout = '10s'"))
            cached = db.get(Defect, defect_id)
            assert cached.version == 1
            request = ApprovalRequest(expected_version=1, description=f"Review {index}")
            barrier.wait(timeout=10)
            try:
                return approve_defect(
                    db, defect_id, actors[index], keys[index], request
                )
            except HTTPException as error:
                assert error.status_code == 409
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(approve, [0, 0 if replay else 1]))

    if replay:
        assert results[0] is not None and results[0] == results[1]
    else:
        assert results.count(None) == 1
    winner = 0 if results[0] else 1
    with Session(test_engine) as db:
        saved = db.get(Defect, defect_id)
        assert (saved.status, saved.version, saved.description) == (
            "Approved",
            2,
            f"Review {winner}",
        )
        history = get_history(db, defect_id)
        assert [event.new_status for event in history] == ["Draft", "Approved"]
        assert history[1].actor_id == actors[winner]
        receipts = db.scalars(
            select(RequestReceipt).where(RequestReceipt.request_id.in_(keys))
        )
        assert receipts.one().request_id == keys[winner]
