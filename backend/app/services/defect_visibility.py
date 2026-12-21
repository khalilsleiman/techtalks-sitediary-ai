from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.core.permissions import (
    require_active_project,
    require_project_contractor,
    require_project_member,
)
from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.services.workflow import DefectStatus


def visible_defects(db: Session, project_id: UUID, user_id: UUID):
    member = require_project_member(db, project_id, user_id)
    query = select(Defect).where(Defect.project_id == project_id)
    if member.role == "engineer":
        return query
    if member.role != "contractor" or not inspect(db.connection()).has_table(
        "defect_assignments"
    ):
        raise HTTPException(403, "You do not have access to defects in this project.")
    assigned = (
        select(1)
        .select_from(DefectAssignment)
        .where(
            DefectAssignment.project_id == Defect.project_id,
            DefectAssignment.defect_id == Defect.id,
            DefectAssignment.contractor_id == user_id,
            DefectAssignment.ended_at.is_(None),
        )
    )
    return query.where(assigned.exists())


def visible_defect(
    db: Session, project_id: UUID, user_id: UUID, defect_id: UUID
) -> Defect:
    defect = db.scalar(
        visible_defects(db, project_id, user_id).where(Defect.id == defect_id)
    )
    if defect is None:
        raise HTTPException(404, "Defect not found")
    return defect


def require_current_assignment(
    db: Session,
    project_id: UUID,
    user_id: UUID,
    defect_id: UUID,
    *,
    for_update: bool = False,
) -> Defect:
    """For contractor actions. Lock membership and assignment during writes."""
    require_project_contractor(db, project_id, user_id, for_update=for_update)
    if for_update:
        # Match assignment writes before taking any assignment row locks.
        require_active_project(db, project_id, for_update=True)
    defect = visible_defect(db, project_id, user_id, defect_id)
    if for_update:
        current = (
            select(DefectAssignment.defect_id)
            .where(
                DefectAssignment.project_id == project_id,
                DefectAssignment.defect_id == defect_id,
                DefectAssignment.contractor_id == user_id,
                DefectAssignment.ended_at.is_(None),
            )
            .with_for_update(read=True)
        )
        if db.scalar(current) is None:
            raise HTTPException(404, "Defect not found")
    return defect


def require_no_open_assignments(db: Session, project_id: UUID, user_id: UUID) -> None:
    """Call with the contractor membership locked against SDA-14 assignment."""
    if not inspect(db.connection()).has_table("defect_assignments"):
        raise HTTPException(409, "Cannot verify current assignments.")
    current = (
        select(DefectAssignment.defect_id)
        .join(Defect, Defect.id == DefectAssignment.defect_id)
        .where(
            Defect.status != DefectStatus.CLOSED,
            DefectAssignment.project_id == project_id,
            DefectAssignment.contractor_id == user_id,
            DefectAssignment.ended_at.is_(None),
        )
    )
    if db.scalar(select(current.exists())):
        raise HTTPException(
            409, "Reassign open defects before changing this contractor."
        )
