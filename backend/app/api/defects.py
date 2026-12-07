from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.api.defect_uploads import DraftWrite, draft_body, draft_request_docs
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_csrf
from app.models.defect import Defect
from app.models.photo import Photo
from app.models.user import User
from app.schemas.ai_suggestion import (
    AcceptSuggestion,
    DiscardSuggestion,
    SuggestionDetails,
    SuggestionRequest,
)
from app.schemas.defect import (
    ApprovalRequest,
    ApprovalResponse,
    DefectCreate,
    DefectDetails,
    DefectEdit,
    InspectionPhotoDetails,
)
from app.services.defect_approval import approve_defect
from app.services.defect_service import save_defect
from app.services.defect_suggestions import request_suggestion, review_suggestion
from app.services.defect_visibility import visible_defect, visible_defects
from app.services.photo_storage import get_photo_storage


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/projects/{project_id}/defects",
    tags=["Defects"],
    dependencies=[Depends(prevent_caching)],
)
defect_router = APIRouter(
    prefix="/defects", tags=["Defects"], dependencies=[Depends(prevent_caching)]
)
IMAGE_RESPONSES = {200: {"content": {"image/jpeg": {}, "image/png": {}}}}
Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
RequestID = Annotated[UUID, Header(alias="X-Request-ID")]


@router.post(
    "",
    status_code=201,
    dependencies=[Depends(require_csrf)],
    openapi_extra=draft_request_docs(DefectCreate),
)
def register(
    project_id: UUID,
    db: Database,
    user: CurrentUser,
    request_id: RequestID,
    draft: Annotated[DraftWrite, Depends(draft_body(DefectCreate))],
) -> DefectDetails:
    return save_defect(
        db, project_id, user.id, request_id, draft.data, photos=draft.photos
    )


@router.get("", response_model=list[DefectDetails])
def list_defects(project_id: UUID, db: Database, user: CurrentUser):
    query = visible_defects(db, project_id, user.id).order_by(
        Defect.created_at.desc(), Defect.id
    )
    return db.scalars(query).all()


@router.get("/{defect_id}", response_model=DefectDetails)
def get_defect(project_id: UUID, defect_id: UUID, db: Database, user: CurrentUser):
    return visible_defect(db, project_id, user.id, defect_id)


@router.patch(
    "/{defect_id}",
    dependencies=[Depends(require_csrf)],
    openapi_extra=draft_request_docs(DefectEdit),
)
def edit_draft(
    project_id: UUID,
    defect_id: UUID,
    db: Database,
    user: CurrentUser,
    request_id: RequestID,
    draft: Annotated[DraftWrite, Depends(draft_body(DefectEdit))],
) -> DefectDetails:
    return save_defect(
        db,
        project_id,
        user.id,
        request_id,
        draft.data,
        defect_id=defect_id,
        photos=draft.photos,
    )


def original_photos(db: Session, project_id: UUID, user_id: UUID, defect_id: UUID):
    defect = visible_defect(db, project_id, user_id, defect_id)
    return select(Photo).where(
        Photo.defect_id == defect.id, Photo.submission_id.is_(None)
    )


@router.get("/{defect_id}/photos", response_model=list[InspectionPhotoDetails])
def list_original_photos(
    project_id: UUID, defect_id: UUID, db: Database, user: CurrentUser
):
    photos = original_photos(db, project_id, user.id, defect_id)
    return db.scalars(photos.order_by(Photo.uploaded_at, Photo.id)).all()


@router.get(
    "/{defect_id}/photos/{photo_id}",
    response_class=StreamingResponse,
    responses=IMAGE_RESPONSES,
)
def view_original_photo(
    project_id: UUID, defect_id: UUID, photo_id: UUID, db: Database, user: CurrentUser
):
    photos = original_photos(db, project_id, user.id, defect_id)
    photo = db.scalar(photos.where(Photo.id == photo_id))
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


@defect_router.post("/{defect_id}/approval", dependencies=[Depends(require_csrf)])
def approve(
    defect_id: UUID,
    data: ApprovalRequest,
    db: Database,
    user: CurrentUser,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> ApprovalResponse:
    return approve_defect(db, defect_id, user.id, key, data)


@defect_router.get(
    "/{defect_id}/photos/{photo_id}",
    response_class=StreamingResponse,
    responses=IMAGE_RESPONSES,
)
def get_defect_photo(defect_id: UUID, photo_id: UUID, db: Database, user: CurrentUser):
    project_id = db.scalar(select(Defect.project_id).where(Defect.id == defect_id))
    if project_id is not None:
        try:
            return view_original_photo(project_id, defect_id, photo_id, db, user)
        except HTTPException as exc:
            if exc.status_code not in (403, 404):
                raise
    raise HTTPException(404, "Photograph not found")


@router.post("/{defect_id}/suggestions", dependencies=[Depends(require_csrf)])
def suggest(
    project_id: UUID,
    defect_id: UUID,
    data: SuggestionRequest,
    db: Database,
    user: CurrentUser,
    request_id: RequestID,
) -> SuggestionDetails:
    return request_suggestion(db, project_id, defect_id, user.id, request_id, data)


@router.patch(
    "/{defect_id}/suggestions/{suggestion_id}", dependencies=[Depends(require_csrf)]
)
def review(
    project_id: UUID,
    defect_id: UUID,
    suggestion_id: UUID,
    data: AcceptSuggestion | DiscardSuggestion,
    db: Database,
    user: CurrentUser,
) -> DefectDetails:
    return review_suggestion(db, project_id, defect_id, user.id, suggestion_id, data)
