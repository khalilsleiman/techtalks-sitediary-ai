"""Story 1 - Engineers assign approved defects to contractors (API-12).

POST /defects/{defect_id}/assignment    assign or reassign
GET  /projects/{project_id}/contractors  active contractors to choose from
"""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (
    get_active_membership,
    get_current_assignment,
    get_current_user,
    require_csrf,
)
from app.database import get_db
from app.errors import ApiError, not_found
from app.models import (
    Defect,
    DefectAssignment,
    DefectStatusHistory,
    ProjectMember,
    RequestReceipt,
    User,
)
from app.schemas import (
    AssignDefectRequest,
    AssignDefectResponse,
    AssignmentResult,
    ContractorListResponse,
    ContractorOption,
)
from app.workflow import (
    AssignmentKind,
    DefectStatus,
    ProjectRole,
    assignment_kind,
    is_valid_due_date,
)

router = APIRouter(tags=["assignments"])


def _payload_hash(defect_id: uuid.UUID, body: AssignDefectRequest) -> str:
    payload = {
        "operation": "assign_defect",
        "defect_id": str(defect_id),
        "contractor_id": str(body.contractor_id),
        "due_date": body.due_date.isoformat(),
        "expected_version": body.expected_version,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _next_sequence_no(db: Session, defect_id: uuid.UUID) -> int:
    current_max = db.execute(
        select(func.max(DefectStatusHistory.sequence_no)).where(
            DefectStatusHistory.defect_id == defect_id
        )
    ).scalar_one()
    return (current_max or 0) + 1


@router.post("/defects/{defect_id}/assignment", response_model=AssignDefectResponse)
def assign_defect(
    defect_id: uuid.UUID,
    body: AssignDefectRequest,
    idempotency_key: Annotated[uuid.UUID, Header(alias="Idempotency-Key")],
    user: Annotated[User, Depends(require_csrf)],
    db: Annotated[Session, Depends(get_db)],
) -> AssignDefectResponse:
    # 1. Lock the defect so assignment, reassignment and repair submission
    #    cannot interleave on the same record.
    defect = db.execute(
        select(Defect).where(Defect.id == defect_id).with_for_update()
    ).scalar_one_or_none()
    if defect is None:
        raise not_found()

    # 2. Only an active engineer of this project may assign.
    membership = get_active_membership(db, defect.project_id, user.id)
    if membership is None:
        raise not_found()
    if membership.role != ProjectRole.ENGINEER.value:
        current = get_current_assignment(db, defect.id)
        if current is not None and current.contractor_id == user.id:
            # The contractor can see this defect but may not assign it.
            raise ApiError(403, "FORBIDDEN", "Only a project engineer can assign defects.")
        raise not_found()

    # 3. Idempotency: a matching retry returns the saved result.
    payload_hash = _payload_hash(defect_id, body)
    receipt = db.get(RequestReceipt, (user.id, idempotency_key))
    if receipt is not None:
        if receipt.payload_hash != payload_hash:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This request key was already used for a different request.")
        return AssignDefectResponse.model_validate(receipt.result)

    # 4. Optimistic version check.
    if body.expected_version != defect.version:
        raise ApiError(409, "VERSION_CONFLICT", "This defect has changed. Refresh to see the latest version.")

    # 5. Workflow state: Approved -> first assignment; Assigned/Rejected -> reassignment.
    current = get_current_assignment(db, defect.id)
    status = DefectStatus(defect.status)
    kind = assignment_kind(status, has_current_assignment=current is not None)
    if kind is None:
        raise ApiError(
            409,
            "INVALID_STATE",
            f"A defect in status '{status.value}' cannot be assigned.",
        )

    # 6. Validate the request fields.
    today = datetime.now(UTC).date()
    if not is_valid_due_date(body.due_date, today):
        raise ApiError(422, "VALIDATION_ERROR", "The due date cannot be in the past.", field="due_date")

    contractor_membership = get_active_membership(db, defect.project_id, body.contractor_id)
    contractor = db.get(User, body.contractor_id)
    if (
        contractor_membership is None
        or contractor_membership.role != ProjectRole.CONTRACTOR.value
        or contractor is None
        or not contractor.is_active
    ):
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            "Choose an active contractor who belongs to this project.",
            field="contractor_id",
        )

    # 7. Write everything in one transaction.
    now = datetime.now(UTC)
    previous_assignment_id = None
    if current is not None:
        current.ended_at = now  # handover time for the outgoing contractor
        previous_assignment_id = current.id

    new_assignment = DefectAssignment(
        id=uuid.uuid4(),
        project_id=defect.project_id,
        defect_id=defect.id,
        contractor_id=body.contractor_id,
        assigned_by=user.id,
        assigned_at=now,
        due_date=body.due_date,
    )
    db.add(new_assignment)

    if kind is AssignmentKind.INITIAL:
        db.add(
            DefectStatusHistory(
                id=uuid.uuid4(),
                defect_id=defect.id,
                sequence_no=_next_sequence_no(db, defect.id),
                previous_status=DefectStatus.APPROVED.value,
                new_status=DefectStatus.ASSIGNED.value,
                actor_id=user.id,
                changed_at=now,
            )
        )
        defect.status = DefectStatus.ASSIGNED.value
    # A reassignment keeps the status and adds no status event (TDD 7.2);
    # the closed and new assignment rows are its audit record.

    defect.version += 1

    response = AssignDefectResponse(
        data=AssignmentResult(
            assignment_id=new_assignment.id,
            defect_id=defect.id,
            contractor_id=body.contractor_id,
            assigned_by=user.id,
            assigned_at=now,
            due_date=body.due_date,
            kind=kind,
            previous_assignment_id=previous_assignment_id,
            status=DefectStatus(defect.status),
            version=defect.version,
        )
    )
    db.add(
        RequestReceipt(
            actor_id=user.id,
            request_id=idempotency_key,
            payload_hash=payload_hash,
            result=response.model_dump(mode="json"),
            created_at=now,
        )
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(
            409, "VERSION_CONFLICT", "This defect has changed. Refresh to see the latest version."
        ) from None

    return response


@router.get("/projects/{project_id}/contractors", response_model=ContractorListResponse)
def list_project_contractors(
    project_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ContractorListResponse:
    """Active contractors an engineer can pick in the assignment form."""
    membership = get_active_membership(db, project_id, user.id)
    if membership is None:
        raise not_found()
    if membership.role != ProjectRole.ENGINEER.value:
        raise ApiError(403, "FORBIDDEN", "Only a project engineer can view the contractor list.")

    rows = db.execute(
        select(User)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(
            ProjectMember.project_id == project_id,
            ProjectMember.role == ProjectRole.CONTRACTOR.value,
            ProjectMember.active.is_(True),
            ProjectMember.removed_at.is_(None),
            User.is_active.is_(True),
        )
        .order_by(User.full_name)
    ).scalars()

    return ContractorListResponse(
        data=[ContractorOption(user_id=u.id, full_name=u.full_name, email=u.email) for u in rows]
    )
