"""SDA-16 routes: submit repair evidence and view repair attempts."""

from contextlib import ExitStack
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.api.defect_uploads import DraftWrite, parse_form, read_form
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_current_user_for_write
from app.core.permissions import require_project_contractor
from app.core.rate_limiter import upload_rate_limiter
from app.models.defect import Defect
from app.models.photo import Photo
from app.models.repair_submission import RepairSubmission
from app.models.user import User
from app.schemas.repair import (
    RepairAttempt,
    RepairReviewRequest,
    RepairReviewResponse,
    RepairSubmissionResponse,
)
from app.services.repair_review import review_repair
from app.services.defect_visibility import visible_defect
from app.services.photo_storage import get_photo_storage
from app.services.repair_submission import MAX_NOTES, submit_repair


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/defects", tags=["Repairs"], dependencies=[Depends(prevent_caching)]
)
Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
WriteUser = Annotated[User, Depends(get_current_user_for_write)]


class RepairForm(BaseModel):
    expected_version: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=MAX_NOTES)


def require_visible(db: Session, defect_id: UUID, user_id: UUID) -> Defect:
    """Engineers of the project and the currently assigned contractor only."""
    project_id = db.scalar(select(Defect.project_id).where(Defect.id == defect_id))
    if project_id is not None:
        try:
            return visible_defect(db, project_id, user_id, defect_id)
        except HTTPException as exc:
            if exc.status_code not in (403, 404):
                raise
    raise HTTPException(404, "Defect not found")


async def repair_body(request: Request, defect_id: UUID, user: WriteUser, db: Database):
    media = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media != "multipart/form-data":
        raise HTTPException(415, "Send the repair as multipart/form-data with photos.")
    with ExitStack() as opened:
        try:
            # Reject callers who cannot see the defect before reading any image.
            defect = await run_in_threadpool(require_visible, db, defect_id, user.id)
            await run_in_threadpool(
                require_project_contractor, db, defect.project_id, user.id
            )
            upload_rate_limiter.check_limits(
                ((str(user.id), 10),), "Too many photo uploads. Try again in a minute."
            )
            form = await read_form(request)
            try:
                result = await run_in_threadpool(parse_form, form, RepairForm, opened)
            finally:
                await form.close()
        except ValidationError as exc:
            raise RequestValidationError(
                exc.errors(include_input=False, include_context=False)
            ) from None
        yield result


@router.post("/{defect_id}/repair-submissions", status_code=201)
def submit(
    defect_id: UUID,
    db: Database,
    user: WriteUser,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
    upload: Annotated[DraftWrite, Depends(repair_body)],
) -> RepairSubmissionResponse:
    return submit_repair(
        db,
        defect_id,
        user.id,
        key,
        upload.data.expected_version,
        upload.data.notes,
        upload.photos,
    )


@router.get("/{defect_id}/repair-submissions", response_model=list[RepairAttempt])
def list_attempts(defect_id: UUID, db: Database, user: CurrentUser):
    defect = require_visible(db, defect_id, user.id)
    attempts = db.scalars(
        select(RepairSubmission)
        .where(RepairSubmission.defect_id == defect.id)
        .order_by(RepairSubmission.attempt_no)
    ).all()
    photos = db.execute(
        select(Photo.submission_id, Photo.id)
        .where(Photo.defect_id == defect.id, Photo.submission_id.is_not(None))
        .order_by(Photo.uploaded_at, Photo.id)
    ).all()
    by_attempt: dict[UUID, list[UUID]] = {}
    for submission_id, photo_id in photos:
        by_attempt.setdefault(submission_id, []).append(photo_id)
    return [
        RepairAttempt(
            submission_id=a.id,
            attempt_no=a.attempt_no,
            submitted_at=a.submitted_at,
            notes=a.notes,
                        rejection_reason=a.rejection_reason,
            decision=a.decision,
            reviewed_at=a.reviewed_at,
            photo_ids=by_attempt.get(a.id, []),
        )
        for a in attempts
    ]


@router.get(
    "/{defect_id}/repair-submissions/{submission_id}/photos/{photo_id}",
    response_class=StreamingResponse,
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}}}},
)
def view_repair_photo(
    defect_id: UUID,
    submission_id: UUID,
    photo_id: UUID,
    db: Database,
    user: CurrentUser,
):
    defect = require_visible(db, defect_id, user.id)
    photo = db.scalar(
        select(Photo).where(
            Photo.defect_id == defect.id,
            Photo.submission_id == submission_id,
            Photo.id == photo_id,
        )
    )
    if photo is None:
        raise HTTPException(404, "Photograph not found")
    body = get_photo_storage().open(photo.storage_key)
    return StreamingResponse(
        body.iter_chunks(chunk_size=64 * 1024),
        media_type=photo.media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Vary": "Cookie",
        },
        background=BackgroundTask(body.close),
    )


@router.put("/{defect_id}/repair-submissions/{submission_id}/review")
def review(
    defect_id: UUID,
    submission_id: UUID,
    data: RepairReviewRequest,
    db: Database,
    user: WriteUser,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> RepairReviewResponse:
    return review_repair(db, defect_id, submission_id, user.id, key, data)
