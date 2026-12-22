"""Who may see a defect (TDD 6.1-6.2).

Engineers see every defect in their project. A contractor sees only the
defects currently assigned to them. Everyone else gets 404, so the defect's
existence is not revealed (TDD 6.3).
"""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import require_project_member
from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.project_member import ProjectMember
from app.models.user import User


def latest_assignment(db: Session, defect_id: UUID) -> DefectAssignment | None:
    """The defect's most recent assignment: the current one while the defect
    is open, and the final one after it is closed."""

    return db.scalar(
        select(DefectAssignment)
        .where(DefectAssignment.defect_id == defect_id)
        .order_by(DefectAssignment.assigned_at.desc())
        .limit(1)
    )


def get_visible_defect(
    db: Session,
    user: User,
    defect_id: UUID,
) -> tuple[Defect, ProjectMember]:
    """Return the defect and the caller's membership, or raise 404."""

    defect = db.get(Defect, defect_id)

    if defect is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Defect not found",
        )

    membership = require_project_member(db, defect.project_id, user.id)

    if membership.role == "engineer":
        return defect, membership

    current = db.scalar(
        select(DefectAssignment).where(
            DefectAssignment.defect_id == defect.id,
            DefectAssignment.ended_at.is_(None),
        )
    )

    if current is None or current.contractor_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Defect not found",
        )

    return defect, membership
