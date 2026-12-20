from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import column, inspect, select, table, text
from sqlalchemy.orm import Session

from app.core.permissions import require_project_contractor, require_project_member
from app.models.defect import Defect

# Read only the SDA-14 columns needed for authorization. SDA-10 can be deployed
# before that feature has installed its assignment table.
assignments = table(
    "defect_assignments",
    column("project_id"),
    column("defect_id"),
    column("contractor_id"),
    column("ended_at"),
)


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
        .select_from(assignments)
        .where(
            assignments.c.project_id == Defect.project_id,
            assignments.c.defect_id == Defect.id,
            assignments.c.contractor_id == user_id,
            assignments.c.ended_at.is_(None),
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
    defect = visible_defect(db, project_id, user_id, defect_id)
    if for_update:
        current = (
            select(assignments.c.defect_id)
            .where(
                assignments.c.project_id == project_id,
                assignments.c.defect_id == defect_id,
                assignments.c.contractor_id == user_id,
                assignments.c.ended_at.is_(None),
            )
            .with_for_update(read=True)
        )
        if db.scalar(current) is None:
            raise HTTPException(404, "Defect not found")
    return defect


def require_no_open_assignments(db: Session, project_id: UUID, user_id: UUID) -> None:
    """Call with the contractor membership locked against SDA-14 assignment."""
    if not inspect(db.connection()).has_table("defect_assignments"):
        # Only the known pre-assignment schema can establish absence safely.
        if db.scalars(text("SELECT version_num FROM alembic_version")).all() == [
            "d914ec327a50"
        ]:
            return
        raise HTTPException(409, "Cannot verify current assignments.")
    current = select(assignments.c.defect_id).where(
        assignments.c.project_id == project_id,
        assignments.c.contractor_id == user_id,
        assignments.c.ended_at.is_(None),
    )
    if db.scalar(select(current.exists())):
        raise HTTPException(
            409, "Reassign open defects before changing this contractor."
        )
