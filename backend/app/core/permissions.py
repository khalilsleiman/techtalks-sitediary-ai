from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.user import User


def require_project_creation_permission(user: User) -> None:
    """Ensure the user is authorized to create projects."""

    if not user.is_active or not user.can_create_projects:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to create projects",
        )


def require_project_member(
    db: Session,
    project_id: UUID,
    user_id: UUID,
    *,
    for_update: bool = False,
) -> ProjectMember:
    """Require an active membership in the requested project."""

    statement = select(ProjectMember).where(
        ProjectMember.project_id == project_id,
        ProjectMember.user_id == user_id,
        ProjectMember.active.is_(True),
        ProjectMember.removed_at.is_(None),
    )

    if for_update:
        # FOR NO KEY UPDATE still blocks membership changes, while allowing
        # PostgreSQL to check a defect's foreign key to its creator during review.
        statement = statement.with_for_update(key_share=True).execution_options(
            populate_existing=True
        )

    membership = db.scalar(statement)

    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    return membership


def require_project_engineer(
    db: Session,
    project_id: UUID,
    user_id: UUID,
    *,
    for_update: bool = False,
) -> ProjectMember:
    """Require an active engineer membership."""

    membership = require_project_member(
        db,
        project_id,
        user_id,
        for_update=for_update,
    )

    if membership.role != "engineer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only project engineers can perform this action",
        )

    return membership


def require_active_project(
    db: Session,
    project_id: UUID,
    *,
    for_update: bool = False,
) -> Project:
    """Prevent modifications to archived projects."""

    statement = select(Project).where(
        Project.id == project_id,
    )

    if for_update:
        statement = statement.with_for_update().execution_options(
            populate_existing=True
        )

    project = db.scalar(statement)

    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if project.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived projects are read-only",
        )

    return project


def require_project_contractor(
    db: Session, project_id: UUID, user_id: UUID, *, for_update: bool = False
) -> ProjectMember:
    member = require_project_member(db, project_id, user_id, for_update=for_update)
    if member.role != "contractor":
        raise HTTPException(403, "Only project contractors can perform this action")
    return member
