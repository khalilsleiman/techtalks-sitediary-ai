from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_active_project, require_project_engineer
from app.core.rate_limiter import SlidingWindowLimiter
from app.models.ai_suggestion import AISuggestion
from app.models.defect import Defect
from app.models.photo import Photo
from app.models.user import User
from app.schemas.ai_suggestion import (
    AcceptSuggestion,
    DiscardSuggestion,
    SuggestionDetails,
    SuggestionRequest,
)
from app.schemas.defect import DefectDetails
from app.services.ai_observations import UNAVAILABLE, generate_observation
from app.services.defect_service import project_defect

limiter = SlidingWindowLimiter()
PENDING_WINDOW = timedelta(minutes=2)


def editable_draft(
    db: Session, project_id: UUID, defect_id: UUID, user_id: UUID
) -> Defect:
    require_project_engineer(db, project_id, user_id, for_update=True)
    require_active_project(db, project_id, for_update=True)
    defect = project_defect(db, project_id, defect_id, lock=True)
    if defect.status != "Draft":
        raise HTTPException(
            409, "AI observations are available only for Draft defects."
        )
    return defect


def check_version(defect: Defect, version: int):
    if defect.version != version:
        raise HTTPException(
            409,
            "The draft changed. Reload the defect before requesting another suggestion.",
        )


def request_suggestion(
    db: Session,
    project_id: UUID,
    defect_id: UUID,
    user_id: UUID,
    request_id: UUID,
    data: SuggestionRequest,
) -> SuggestionDetails:
    defect = editable_draft(db, project_id, defect_id, user_id)
    check_version(defect, data.expected_version)
    prior = db.scalar(
        select(AISuggestion).where(
            AISuggestion.requested_by == user_id, AISuggestion.request_id == request_id
        )
    )
    if prior is not None:
        if (prior.defect_id, prior.photo_id, prior.draft_version) != (
            defect_id,
            data.photo_id,
            data.expected_version,
        ):
            raise HTTPException(409, "Request ID already used with different input.")
        if prior.state == "ready":
            return SuggestionDetails.model_validate(prior)
        if prior.state == "failed":
            raise HTTPException(503, UNAVAILABLE)
        raise HTTPException(
            409, "This suggestion request is in progress or has already been reviewed."
        )
    if not get_settings().openai_api_key.strip():
        raise HTTPException(503, UNAVAILABLE)
    photo = db.scalar(
        select(Photo).where(
            Photo.id == data.photo_id,
            Photo.defect_id == defect_id,
            Photo.submission_id.is_(None),
            Photo.media_type.in_(("image/jpeg", "image/png")),
        )
    )
    if photo is None:
        raise HTTPException(404, "Original inspection photograph not found.")
    # The project lock serializes reservations, including requests from other
    # tabs with a fresh ID. Bound the wait if a worker exits during external I/O.
    pending = select(AISuggestion.id).where(
        AISuggestion.requested_by == user_id,
        AISuggestion.defect_id == defect_id,
        AISuggestion.photo_id == photo.id,
        AISuggestion.draft_version == defect.version,
        AISuggestion.state == "pending",
        AISuggestion.created_at >= func.now() - PENDING_WINDOW,
    )
    if db.scalar(select(pending.exists())):
        raise HTTPException(
            409, "Observations for this photograph are already being generated."
        )
    limiter.check_limits(
        ((str(user_id), 5),),
        "Too many AI requests. Try again in a minute or continue manually.",
    )
    storage_key, media_type, description = (
        photo.storage_key,
        photo.media_type,
        defect.description,
    )
    row = AISuggestion(
        request_id=request_id,
        requested_by=user_id,
        defect_id=defect_id,
        photo_id=photo.id,
        draft_version=defect.version,
        state="pending",
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if (
            getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            == "uq_ai_suggestion_request"
        ):
            raise HTTPException(
                409, "Request ID already used with different input."
            ) from None
        raise
    suggestion_id = row.id
    db.commit()  # Release all locks and the connection during external I/O.
    try:
        generated = generate_observation(storage_key, media_type, description)
        db.expire_all()  # Recheck permissions, archival and version after the network call.
        if not db.scalar(select(User.is_active).where(User.id == user_id)):
            raise HTTPException(401, "Invalid user account")
        current = editable_draft(db, project_id, defect_id, user_id)
        check_version(current, data.expected_version)
    except HTTPException:
        db.rollback()
        db.get(AISuggestion, suggestion_id).state = "failed"
        db.commit()
        raise
    row.observations = generated.observations
    row.suggested_category = generated.suggested_category
    row.draft_description = generated.draft_description
    row.state = "ready"
    result = SuggestionDetails.model_validate(row)
    db.commit()
    return result


def review_suggestion(
    db: Session,
    project_id: UUID,
    defect_id: UUID,
    user_id: UUID,
    suggestion_id: UUID,
    data: AcceptSuggestion | DiscardSuggestion,
) -> DefectDetails:
    defect = editable_draft(db, project_id, defect_id, user_id)
    row = db.scalar(
        select(AISuggestion)
        .where(
            AISuggestion.id == suggestion_id,
            AISuggestion.defect_id == defect_id,
            AISuggestion.requested_by == user_id,
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Suggestion not found.")
    if row.state == data.decision and (
        isinstance(data, DiscardSuggestion) or row.accepted_text == data.description
    ):
        return DefectDetails.model_validate(defect)
    if row.state != "ready":
        raise HTTPException(409, "This suggestion is no longer available for review.")
    if isinstance(data, AcceptSuggestion):
        check_version(defect, row.draft_version)
        defect.description = row.accepted_text = data.description
        defect.version += 1
    row.state = data.decision
    result = DefectDetails.model_validate(defect)
    db.commit()
    return result
