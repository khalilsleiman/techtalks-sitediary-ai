"""SDA-16: the assigned contractor submits repair evidence (API-13)."""

from collections.abc import Sequence
from contextlib import ExitStack
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_active_project, require_project_member
from app.models.defect import Defect
from app.models.photo import Photo
from app.models.repair_submission import RepairSubmission
from app.schemas.repair import (
    MAX_NOTES,
    RepairSubmissionResponse,
    RepairSubmissionResult,
)
from app.services.audit import record_transition
from app.services.defect_assignment import current_assignment
from app.services.defect_service import project_defect
from app.services.defect_visibility import visible_defect
from app.services.idempotency_service import (
    complete_request,
    generate_payload_hash,
    reserve_request,
)
from app.services.inspection_images import InspectionImage
from app.services.photo_storage import get_photo_storage
from app.services.workflow import DefectStatus, ProjectRole

SUBMITTABLE = {DefectStatus.ASSIGNED, DefectStatus.REJECTED}


def clean_notes(notes: str | None) -> str | None:
    if notes is None:
        return None
    if "\x00" in notes:
        raise HTTPException(422, "Remove null characters from the repair notes.")
    notes = notes.strip()
    if len(notes) > MAX_NOTES:
        raise HTTPException(
            422, f"Repair notes must be at most {MAX_NOTES} characters."
        )
    return notes or None


def submit_repair(
    db: Session,
    defect_id: UUID,
    actor_id: UUID,
    key: UUID,
    expected_version: int,
    notes: str | None,
    photos: Sequence[InspectionImage],
) -> RepairSubmissionResponse:
    try:
        project_id = db.scalar(select(Defect.project_id).where(Defect.id == defect_id))
        if project_id is None:
            raise HTTPException(404, "Defect not found")
        # Same membership -> project -> defect lock order as assignment.
        try:
            member = require_project_member(db, project_id, actor_id, for_update=True)
            visible_defect(db, project_id, actor_id, defect_id)
        except HTTPException as exc:
            if exc.status_code in (403, 404):
                raise HTTPException(404, "Defect not found") from None
            raise
        if member.role != ProjectRole.CONTRACTOR:
            raise HTTPException(403, "Only the assigned contractor can submit a repair")
        require_active_project(db, project_id, for_update=True)

        # Recheck the locked assignment even when returning an earlier receipt.
        defect = project_defect(db, project_id, defect_id, lock=True)
        assignment = current_assignment(db, defect.id, lock=True)
        if assignment is None or assignment.contractor_id != actor_id:
            # A former contractor must not learn the defect still exists.
            raise HTTPException(404, "Defect not found")

        notes = clean_notes(notes)
        fingerprint = generate_payload_hash(
            "submit_repair",
            {
                "defect_id": str(defect_id),
                "expected_version": expected_version,
                "notes": notes,
                "photos": [image.input_hash for image in photos],
            },
        )
        receipt = reserve_request(db, actor_id, key, fingerprint)
        if receipt is not None:
            db.commit()
            return RepairSubmissionResponse.model_validate(receipt)

        if not photos:
            raise HTTPException(422, "Add an after-repair photo before submitting.")

        if DefectStatus(defect.status) not in SUBMITTABLE:
            raise HTTPException(
                409, f"A defect in status '{defect.status}' cannot receive a repair."
            )
        if defect.version != expected_version:
            raise HTTPException(409, "The defect changed. Reload it before submitting.")

        last_attempt = db.scalar(
            select(func.max(RepairSubmission.attempt_no)).where(
                RepairSubmission.defect_id == defect.id
            )
        )
        submission = RepairSubmission(
            defect_id=defect.id,
            assignment_id=assignment.id,
            attempt_no=(last_attempt or 0) + 1,
            notes=notes,
        )
        db.add(submission)
        db.flush()

        # Checks the rule, bumps the version and writes the linked history event.
        record_transition(
            db,
            defect,
            DefectStatus.REPAIR_SUBMITTED,
            actor_id,
            ProjectRole.CONTRACTOR,
            submission_id=submission.id,
        )

        with ExitStack() as cleanup:
            storage = get_photo_storage()
            photo_ids: list[UUID] = []
            for image in photos:
                photo_id = uuid4()
                extension = "jpg" if image.media_type == "image/jpeg" else "png"
                storage_key = (
                    f"projects/{project_id}/defects/{defect.id}"
                    f"/repairs/{submission.id}/{photo_id}.{extension}"
                )
                cleanup.callback(storage.discard_uncommitted, storage_key)
                storage.put(storage_key, image.media_type, image.body)
                db.add(
                    Photo(
                        id=photo_id,
                        defect_id=defect.id,
                        submission_id=submission.id,
                        uploaded_by=actor_id,
                        storage_key=storage_key,
                        media_type=image.media_type,
                    )
                )
                photo_ids.append(photo_id)

            result = RepairSubmissionResponse(
                data=RepairSubmissionResult(
                    submission_id=submission.id,
                    defect_id=defect.id,
                    attempt_no=submission.attempt_no,
                    photo_ids=photo_ids,
                    notes=notes,
                    status=defect.status,
                    version=defect.version,
                )
            )
            complete_request(db, actor_id, key, result.model_dump(mode="json"))
            try:
                db.commit()
            except IntegrityError:
                raise HTTPException(
                    503, "The repair could not be saved. Please retry."
                ) from None
            except Exception as exc:
                # A lost COMMIT acknowledgement may mean the rows are durable.
                cleanup.pop_all()
                if isinstance(exc, DBAPIError):
                    raise HTTPException(
                        503,
                        "Submission could not be confirmed. Retry with the same photos.",
                    ) from None
                raise
            cleanup.pop_all()
        return result
    except Exception:
        db.rollback()
        raise
