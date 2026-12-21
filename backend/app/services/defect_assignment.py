"""SDA-14: engineers assign approved defects to contractors (API-12)."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import (
    require_active_project,
    require_project_engineer,
    require_project_member,
)
from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.project_member import ProjectMember
from app.models.user import User
from app.schemas.assignment import (
    AssignmentRequest,
    AssignmentResponse,
    AssignmentResult,
    ContractorOption,
    CurrentAssignment,
)
from app.services.assignment_rules import assignment_kind, is_valid_due_date
from app.services.audit import record_transition
from app.services.defect_service import project_defect
from app.services.defect_visibility import visible_defect, visible_defects
from app.services.idempotency_service import (
    complete_request,
    generate_payload_hash,
    reserve_request,
)
from app.services.workflow import DefectStatus, ProjectRole


def current_assignment(
    db: Session, defect_id: UUID, *, lock: bool = False
) -> DefectAssignment | None:
    query = select(DefectAssignment).where(
        DefectAssignment.defect_id == defect_id,
        DefectAssignment.ended_at.is_(None),
    )
    return db.scalar(query.with_for_update() if lock else query)


def read_current_assignment(
    db: Session, project_id: UUID, defect_id: UUID, actor_id: UUID
) -> CurrentAssignment:
    # Check visibility and read the current row in the same statement. A
    # handover must never disclose the incoming contractor to the outgoing one.
    visible_ids = visible_defects(db, project_id, actor_id).with_only_columns(Defect.id)
    row = db.execute(
        select(User.full_name, DefectAssignment.assigned_at, DefectAssignment.due_date)
        .join(DefectAssignment, DefectAssignment.contractor_id == User.id)
        .where(
            DefectAssignment.project_id == project_id,
            DefectAssignment.defect_id == defect_id,
            DefectAssignment.defect_id.in_(visible_ids),
            DefectAssignment.ended_at.is_(None),
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Current assignment not found")
    return CurrentAssignment(
        contractor_name=row.full_name,
        assigned_at=row.assigned_at.astimezone(UTC),
        due_date=row.due_date,
    )


def require_contractor(db: Session, project_id: UUID, user_id: UUID) -> None:
    """The assignee must be an active contractor of the same project."""
    contractor = db.scalar(
        select(ProjectMember.user_id)
        .join(User, User.id == ProjectMember.user_id)
        .where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
            ProjectMember.role == ProjectRole.CONTRACTOR,
            ProjectMember.active.is_(True),
            ProjectMember.removed_at.is_(None),
            User.is_active.is_(True),
        )
        .with_for_update(of=ProjectMember, read=True)
    )
    if contractor is None:
        raise HTTPException(
            422, "Choose an active contractor who belongs to this project."
        )


def assign_defect(
    db: Session, defect_id: UUID, actor_id: UUID, key: UUID, data: AssignmentRequest
) -> AssignmentResponse:
    try:
        project_id = db.scalar(select(Defect.project_id).where(Defect.id == defect_id))
        if project_id is None:
            raise HTTPException(404, "Defect not found")
        # Same membership -> project -> defect lock order as approval.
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
            raise HTTPException(403, "Only project engineers can assign defects")

        require_active_project(db, project_id, for_update=True)
        fingerprint = generate_payload_hash(
            "assign_defect",
            {"defect_id": str(defect_id), **data.model_dump(mode="json")},
        )
        receipt = reserve_request(db, actor_id, key, fingerprint)
        if receipt is not None:
            db.commit()
            return AssignmentResponse.model_validate(receipt)

        defect = project_defect(db, project_id, defect_id, lock=True)
        current = current_assignment(db, defect.id, lock=True)
        kind = assignment_kind(DefectStatus(defect.status), current is not None)
        if kind is None:
            raise HTTPException(
                409, f"A defect in status '{defect.status}' cannot be assigned."
            )
        if defect.version != data.expected_version:
            raise HTTPException(409, "The defect changed. Reload it before assigning.")
        if not is_valid_due_date(data.due_date, datetime.now(UTC).date()):
            raise HTTPException(422, "The due date cannot be in the past.")
        require_contractor(db, project_id, data.contractor_id)

        now = datetime.now(UTC)
        previous_id = None
        if current is not None:
            # Handover: close the outgoing assignment at the same instant.
            current.ended_at = now
            previous_id = current.id
            db.flush()  # free the one-open-assignment index before the insert

        assignment = DefectAssignment(
            project_id=project_id,
            defect_id=defect.id,
            contractor_id=data.contractor_id,
            assigned_by=actor_id,
            assigned_at=now,
            due_date=data.due_date,
        )
        db.add(assignment)
        db.flush()

        if kind == "initial":
            # Checks the rule, bumps the version and writes the event.
            record_transition(
                db, defect, DefectStatus.ASSIGNED, actor_id, ProjectRole(member.role)
            )
        else:
            # Reassignment adds no status event but still changes the defect
            # (TDD 7.2); the closed and new assignment rows are its audit record.
            defect.version = defect.version + 1
            db.flush()

        result = AssignmentResponse(
            data=AssignmentResult(
                assignment_id=assignment.id,
                defect_id=defect.id,
                contractor_id=assignment.contractor_id,
                assigned_by=actor_id,
                assigned_at=now,
                due_date=assignment.due_date,
                kind=kind,
                previous_assignment_id=previous_id,
                status="Assigned"
                if defect.status == DefectStatus.ASSIGNED
                else "Rejected",
                version=defect.version,
            )
        )
        complete_request(db, actor_id, key, result.model_dump(mode="json"))
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def list_contractors(
    db: Session, project_id: UUID, actor_id: UUID
) -> list[ContractorOption]:
    """Active contractors an engineer can choose in the assignment form."""
    require_project_engineer(db, project_id, actor_id)
    rows = db.execute(
        select(User.id, User.full_name, User.email)
        .join(ProjectMember, ProjectMember.user_id == User.id)
        .where(
            ProjectMember.project_id == project_id,
            ProjectMember.role == ProjectRole.CONTRACTOR,
            ProjectMember.active.is_(True),
            ProjectMember.removed_at.is_(None),
            User.is_active.is_(True),
        )
        .order_by(User.full_name, User.id)
    ).all()
    return [
        ContractorOption(user_id=row.id, full_name=row.full_name, email=row.email)
        for row in rows
    ]
