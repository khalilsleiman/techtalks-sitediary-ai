"""Collects a defect's data from the database and turns it into a PDF.

pdf_report.py draws the PDF; this module only gathers the data and checks
who may download it (PRD R5, BR-06; TDD API-15).
"""

from contextlib import closing
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.photo import Photo
from app.models.project import Project
from app.models.repair_submission import RepairSubmission
from app.models.site_area import SiteArea
from app.models.user import User
from app.services.defect_access import get_visible_defect, latest_assignment
from app.services.history_service import history_with_actor_names
from app.services.pdf_report import (
    DefectReport,
    HistoryEvent,
    PhotoLoader,
    PhotoUnavailableError,
    RepairAttempt,
    ReportPhoto,
    build_defect_pdf,
)
from app.services.photo_storage import PhotoStorage


def area_label(area: SiteArea) -> str:
    """'Block A / Floor 3 / Bedroom' from the area's filled-in parts."""

    parts = [area.building, area.floor, area.room, area.grid_line]
    return " / ".join(part.strip() for part in parts if part and part.strip())


def photo_loader(storage: PhotoStorage) -> PhotoLoader:
    """Read a photo's bytes from private storage; any failure means the
    photo is unavailable, so no incomplete report is produced."""

    def load(storage_key: str) -> bytes:
        try:
            with closing(storage.open(storage_key)) as body:
                return body.read()
        except Exception as error:
            raise PhotoUnavailableError("Photo unavailable.") from error

    return load


def user_name(db: Session, user_id: UUID | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return user.full_name if user else None


def report_photos(db: Session, defect_id: UUID, submission_id: UUID | None, label: str):
    photos = db.scalars(
        select(Photo)
        .where(
            Photo.defect_id == defect_id,
            Photo.submission_id.is_(None)
            if submission_id is None
            else Photo.submission_id == submission_id,
        )
        .order_by(Photo.uploaded_at, Photo.id)
    ).all()
    return [
        ReportPhoto(storage_key=photo.storage_key, caption=f"{label} {number}")
        for number, photo in enumerate(photos, start=1)
    ]


def repair_attempts(db: Session, defect_id: UUID) -> list[RepairAttempt]:
    rows = db.execute(
        select(RepairSubmission, DefectAssignment.contractor_id)
        .join(DefectAssignment, DefectAssignment.id == RepairSubmission.assignment_id)
        .where(RepairSubmission.defect_id == defect_id)
        .order_by(RepairSubmission.attempt_no)
    ).all()

    return [
        RepairAttempt(
            attempt_no=attempt.attempt_no,
            contractor_name=user_name(db, contractor_id) or "—",
            submitted_at=attempt.submitted_at,
            decision=attempt.decision,
            rejection_reason=attempt.rejection_reason,
            notes=attempt.notes,
            reviewed_by=user_name(db, attempt.reviewed_by),
            reviewed_at=attempt.reviewed_at,
            photos=report_photos(
                db, defect_id, attempt.id, f"Attempt {attempt.attempt_no} photo"
            ),
        )
        for attempt, contractor_id in rows
    ]


def build_report(db: Session, defect: Defect) -> DefectReport:
    project = db.get(Project, defect.project_id)
    area = db.get(SiteArea, defect.area_id)
    assignment = latest_assignment(db, defect.id)

    history = [
        HistoryEvent(
            sequence_no=event.sequence_no,
            attempt_no=attempt.attempt_no if attempt else None,
            previous_status=event.previous_status,
            new_status=event.new_status,
            actor_name=full_name,
            changed_at=event.changed_at,
        )
        for event, full_name, attempt in history_with_actor_names(db, defect.id)
    ]

    return DefectReport(
        reference_code=defect.reference_code,
        defect_id=str(defect.id),
        project_name=project.name,
        location=area_label(area),
        description=defect.description,
        category=getattr(defect, "category", None),
        status=defect.status,
        created_by=user_name(db, defect.created_by) or "—",
        created_at=defect.created_at,
        contractor_name=user_name(db, assignment.contractor_id) if assignment else None,
        due_date=assignment.due_date if assignment else None,
        original_photos=report_photos(db, defect.id, None, "Original photo"),
        attempts=repair_attempts(db, defect.id),
        history=history,
        generated_at=datetime.now(UTC),
    )


def require_report_access(
    db: Session,
    user: User,
    defect_id: UUID,
) -> Defect:

    defect, membership = get_visible_defect(db, user, defect_id)

    if membership.role != "engineer":
        # The assigned contractor can see the defect but may not export it (TDD 6.2).
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project engineers can download defect reports",
        )

    return defect


def export_defect_pdf(
    db: Session, defect: Defect, storage: PhotoStorage
) -> tuple[str, bytes]:
    report = build_report(db, defect)

    try:
        pdf = build_defect_pdf(report, photo_loader(storage))
    except PhotoUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="A photo needed for this report is unavailable. Please try again.",
        ) from None

    return defect.reference_code, pdf
