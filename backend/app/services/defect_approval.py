from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_active_project, require_project_member
from app.models.defect import Defect
from app.models.photo import Photo
from app.schemas.defect import ApprovalRequest, ApprovalResponse, ApprovedDefect
from app.services.audit import record_transition
from app.services.defect_service import project_defect
from app.services.defect_visibility import visible_defect
from app.services.idempotency_service import (
    complete_request,
    generate_payload_hash,
    reserve_request,
)
from app.services.workflow import DefectStatus, ProjectRole


def approve_defect(
    db: Session, defect_id: UUID, actor_id: UUID, key: UUID, data: ApprovalRequest
) -> ApprovalResponse:
    try:
        project_id = db.scalar(select(Defect.project_id).where(Defect.id == defect_id))
        if project_id is None:
            raise HTTPException(404, "Defect not found")
        # Use the same membership -> project -> defect lock order as draft edits.
        try:
            member = require_project_member(db, project_id, actor_id, for_update=True)
            if member.role != ProjectRole.ENGINEER:
                visible_defect(db, project_id, actor_id, defect_id)
        except HTTPException as exc:
            if exc.status_code in (403, 404):
                raise HTTPException(404, "Defect not found") from None
            raise
        if member.role != ProjectRole.ENGINEER:
            raise HTTPException(403, "Only project engineers can approve defects")

        require_active_project(db, project_id, for_update=True)
        fingerprint = generate_payload_hash(
            "approve_defect", {"defect_id": str(defect_id), **data.model_dump()}
        )
        receipt = reserve_request(db, actor_id, key, fingerprint)
        if receipt is not None:
            db.commit()
            return ApprovalResponse.model_validate(receipt)

        defect = project_defect(db, project_id, defect_id, lock=True)
        if defect.status != DefectStatus.DRAFT:
            raise HTTPException(409, "Only Draft defects can be approved.")
        if defect.version != data.expected_version:
            raise HTTPException(409, "The draft changed. Reload it before approving.")
        # A non-null, project-matched foreign key guarantees a recorded area.
        # SDA-11 persists original-photo rows only after a validated upload.
        original = select(Photo.id).where(
            Photo.defect_id == defect_id, Photo.submission_id.is_(None)
        )
        if not db.scalar(select(original.exists())):
            raise HTTPException(
                422, "Add an original inspection photograph before approval."
            )

        defect.description = data.description
        defect.category = data.category
        record_transition(
            db, defect, DefectStatus.APPROVED, actor_id, ProjectRole(member.role)
        )
        result = ApprovalResponse(
            data=ApprovedDefect(
                defect_id=defect.id,
                description=defect.description,
                category=defect.category,
                status=DefectStatus.APPROVED,
                version=defect.version,
            )
        )
        complete_request(db, actor_id, key, result.model_dump(mode="json"))
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
