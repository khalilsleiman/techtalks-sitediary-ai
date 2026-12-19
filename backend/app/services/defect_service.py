from collections.abc import Sequence
from contextlib import ExitStack
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_active_project, require_project_engineer
from app.models.defect import Defect, reference_numbers
from app.models.photo import Photo
from app.models.site_area import SiteArea
from app.schemas.defect import DefectCreate, DefectDetails, DefectEdit
from app.services.audit import record_creation
from app.services.idempotency_service import (
    complete_request,
    generate_payload_hash,
    reserve_request,
)
from app.services.inspection_images import InspectionImage
from app.services.photo_storage import get_photo_storage
from app.services.workflow import ProjectRole


def project_defect(
    db: Session, project_id: UUID, defect_id: UUID, *, lock: bool = False
) -> Defect:
    query = select(Defect).where(
        Defect.project_id == project_id, Defect.id == defect_id
    )
    if lock:
        # Check the locked row even when this session already loaded the draft.
        query = query.with_for_update().execution_options(populate_existing=True)
    defect = db.scalar(query)
    if defect is None:
        raise HTTPException(404, "Defect not found")
    return defect


def require_active_area(db: Session, project_id: UUID, area_id: UUID) -> None:
    active_area = (
        select(SiteArea.id)
        .where(
            SiteArea.project_id == project_id,
            SiteArea.id == area_id,
            SiteArea.active.is_(True),
        )
        .with_for_update(read=True)
    )
    if db.scalar(active_area) is None:
        raise HTTPException(422, "Select an active site area in this project")


def save_defect(
    db: Session,
    project_id: UUID,
    user_id: UUID,
    request_id: UUID,
    data: DefectCreate | DefectEdit,
    *,
    defect_id: UUID | None = None,
    photos: Sequence[InspectionImage] = (),
) -> DefectDetails:
    try:
        member = require_project_engineer(db, project_id, user_id, for_update=True)
        require_active_project(db, project_id, for_update=True)
        payload = {
            "project": str(project_id),
            "defect": str(defect_id) if defect_id else None,
            **data.model_dump(mode="json", exclude_unset=True),
        }
        if photos:
            payload["photos"] = [image.input_hash for image in photos]
        fingerprint = generate_payload_hash("register_or_edit_defect", payload)
        receipt = reserve_request(db, user_id, request_id, fingerprint)
        if receipt is not None:
            db.commit()
            return DefectDetails.model_validate(receipt)

        if isinstance(data, DefectCreate):
            require_active_area(db, project_id, data.area_id)
            if not photos:
                raise HTTPException(
                    422, "Add at least one inspection photograph to register a defect."
                )
            number = db.scalar(select(reference_numbers.next_value()))
            defect = Defect(
                project_id=project_id,
                area_id=data.area_id,
                description=data.description,
                created_by=user_id,
                reference_code=f"SDA-DEF-{number:06d}",
            )
            db.add(defect)
        else:
            defect = project_defect(db, project_id, defect_id, lock=True)
            if defect.status != "Draft":
                raise HTTPException(409, "Only Draft defects can be edited")
            if defect.version != data.expected_version:
                raise HTTPException(
                    409, "The defect changed. Reload its details before editing."
                )
            if data.area_id is not None:
                require_active_area(db, project_id, data.area_id)
                defect.area_id = data.area_id
            if data.description is not None:
                defect.description = data.description
            defect.version += 1

        db.flush()
        if isinstance(data, DefectCreate):
            record_creation(db, defect, user_id, ProjectRole(member.role))
        result = DefectDetails.model_validate(defect)
        with ExitStack() as cleanup:
            if photos:
                storage = get_photo_storage()
                for image in photos:
                    photo_id = uuid4()
                    extension = "jpg" if image.media_type == "image/jpeg" else "png"
                    key = f"projects/{project_id}/defects/{defect.id}/original/{photo_id}.{extension}"
                    cleanup.callback(storage.discard_uncommitted, key)
                    storage.put(key, image.media_type, image.body)
                    db.add(
                        Photo(
                            id=photo_id,
                            defect_id=defect.id,
                            uploaded_by=user_id,
                            storage_key=key,
                            media_type=image.media_type,
                        )
                    )
            complete_request(db, user_id, request_id, result.model_dump(mode="json"))
            try:
                db.commit()
            except IntegrityError:
                # PostgreSQL rejected the transaction, including the photo rows.
                raise HTTPException(
                    503, "The draft could not be saved. Please retry."
                ) from None
            except Exception as exc:
                # A lost COMMIT acknowledgement may mean the rows are durable.
                # Preserve their evidence until the outcome can be reconciled.
                cleanup.pop_all()
                if isinstance(exc, DBAPIError):
                    raise HTTPException(
                        503, "Save could not be confirmed. Retry without changing the draft."
                    ) from None
                raise
            cleanup.pop_all()
        return result
    except Exception:
        db.rollback()
        raise
