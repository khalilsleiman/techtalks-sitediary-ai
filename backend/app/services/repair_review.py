"""SDA-17: an engineer rejects or verifies a pending repair (API-14)."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_active_project, require_project_member
from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.repair_submission import RepairSubmission
from app.schemas.repair import (
    RepairReviewRequest,
    RepairReviewResponse,
    RepairReviewResult,
)
from app.services.audit import record_transition
from app.services.defect_service import project_defect
from app.services.defect_visibility import visible_defect
from app.services.idempotency_service import (
    complete_request,
    generate_payload_hash,
    reserve_request,
)
from app.services.workflow import DefectStatus, ProjectRole


def clean_reason(data: RepairReviewRequest) -> str | None:
    reason = (data.rejection_reason or "").strip() or None
    if reason and "\x00" in reason:
        raise HTTPException(422, "Remove null characters from the rejection reason.")
    if data.decision == "Rejected" and reason is None:
        raise HTTPException(422, "Enter a reason for rejecting this repair.")
    if data.decision == "Verified" and reason is not None:
        raise HTTPException(422, "A verified repair does not take a rejection reason.")
    return reason


def review_repair(
    db: Session,
    defect_id: UUID,
    submission_id: UUID,
    actor_id: UUID,
    key: UUID,
    data: RepairReviewRequest,
) -> RepairReviewResponse:
    try:
        project_id = db.scalar(select(Defect.project_id).where(Defect.id == defect_id))
        if project_id is None:
            raise HTTPException(404, "Defect not found")
        # Same membership -> project -> defect lock order as assignment.
        try:
            member = require_project_member(db, project_id, actor_id, for_update=True)
            if member.role != ProjectRole.ENGINEER:
                # A contractor learns the defect exists only if it is theirs.
                visible_defect(db, project_id, actor_id, defect_id)
        except HTTPException as exc:
            if exc.status_code in (403, 404):
                raise HTTPException(404, "Defect not found") from None
            raise
        if member.role != ProjectRole.ENGINEER:
            raise HTTPException(403, "Only project engineers can review repairs")
        require_active_project(db, project_id, for_update=True)

        reason = clean_reason(data)
        fingerprint = generate_payload_hash(
            "review_repair",
            {
                "defect_id": str(defect_id),
                "submission_id": str(submission_id),
                "decision": data.decision,
                "rejection_reason": reason,
                "expected_version": data.expected_version,
            },
        )
        receipt = reserve_request(db, actor_id, key, fingerprint)
        if receipt is not None:
            db.commit()
            return RepairReviewResponse.model_validate(receipt)

        defect = project_defect(db, project_id, defect_id, lock=True)
        submission = db.scalar(
            select(RepairSubmission)
            .where(
                RepairSubmission.id == submission_id,
                RepairSubmission.defect_id == defect.id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if submission is None:
            raise HTTPException(404, "Repair submission not found")
        if (
            submission.decision is not None
            or defect.status != DefectStatus.REPAIR_SUBMITTED
        ):
            raise HTTPException(
                409,
                "This repair has already changed. Refresh to see the latest decision.",
            )
        if defect.version != data.expected_version:
            raise HTTPException(409, "The defect changed. Reload it before reviewing.")

        submitter = db.scalar(
            select(DefectAssignment.contractor_id).where(
                DefectAssignment.id == submission.assignment_id
            )
        )
        if submitter == actor_id:
            raise HTTPException(403, "You cannot review a repair you submitted")

        now = datetime.now(UTC)
        submission.decision = data.decision
        submission.rejection_reason = reason
        submission.reviewed_by = actor_id
        submission.reviewed_at = now
        db.flush()

        new_status = (
            DefectStatus.REJECTED
            if data.decision == "Rejected"
            else DefectStatus.CLOSED
        )
        # Checks the rule, bumps the version and writes the linked history event.
        record_transition(
            db,
            defect,
            new_status,
            actor_id,
            ProjectRole.ENGINEER,
            submission_id=submission.id,
        )

        result = RepairReviewResponse(
            data=RepairReviewResult(
                submission_id=submission.id,
                defect_id=defect.id,
                attempt_no=submission.attempt_no,
                decision=submission.decision,
                rejection_reason=reason,
                reviewed_by=actor_id,
                reviewed_at=now,
                status=defect.status,
                version=defect.version,
            )
        )
        complete_request(db, actor_id, key, result.model_dump(mode="json"))
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
