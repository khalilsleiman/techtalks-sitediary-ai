"""SDA-15: contractors view the defects currently assigned to them."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.defect import Defect
from app.models.defect_assignment import DefectAssignment
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.site_area import SiteArea
from app.schemas.contractor_dashboard import (
    AreaRef,
    AssignedDefect,
    AssignedDefectDetail,
    HistoryEntry,
    ProjectRef,
)
from app.services.dashboard_rules import action_label, area_label, needs_action
from app.services.history_service import history_with_actor_names
from app.services.workflow import DefectStatus, ProjectRole


def assigned_defects_query(user_id: UUID) -> Select:
    """Current assignments of this user, in projects where they are an active
    contractor. The user always comes from the session, never the request."""
    return (
        select(Defect, DefectAssignment, Project, SiteArea)
        .join(
            DefectAssignment,
            (DefectAssignment.defect_id == Defect.id)
            & (DefectAssignment.project_id == Defect.project_id)
            & (DefectAssignment.ended_at.is_(None))
            & (DefectAssignment.contractor_id == user_id),
        )
        .join(
            ProjectMember,
            (ProjectMember.project_id == Defect.project_id)
            & (ProjectMember.user_id == user_id)
            & (ProjectMember.role == ProjectRole.CONTRACTOR)
            & (ProjectMember.active.is_(True))
            & (ProjectMember.removed_at.is_(None)),
        )
        .join(Project, Project.id == Defect.project_id)
        .join(SiteArea, SiteArea.id == Defect.area_id)
    )


def to_item(
    defect: Defect, assignment: DefectAssignment, project: Project, area: SiteArea
) -> AssignedDefect:
    status = DefectStatus(defect.status)
    return AssignedDefect(
        defect_id=defect.id,
        reference_code=defect.reference_code,
        description=defect.description,
        category=defect.category,
        status=status.value,
        needs_action=project.status == "active" and needs_action(status),
        action_label=action_label(status)
        if project.status == "active"
        else "Archived project",
        due_date=assignment.due_date,
        assigned_at=assignment.assigned_at,
        version=defect.version,
        project=ProjectRef(id=project.id, name=project.name),
        area=AreaRef(
            id=area.id,
            label=area_label(area.building, area.floor, area.room, area.grid_line),
        ),
    )


def list_assigned_defects(
    db: Session,
    user_id: UUID,
    *,
    status: DefectStatus | None = None,
    project_id: UUID | None = None,
) -> list[AssignedDefect]:
    query = assigned_defects_query(user_id)
    if status is not None:
        query = query.where(Defect.status == status.value)
    if project_id is not None:
        query = query.where(Defect.project_id == project_id)
    items = [to_item(*row) for row in db.execute(query)]
    # Work to do first, then the nearest due date.
    items.sort(key=lambda i: (not i.needs_action, i.due_date, i.reference_code))
    return items


def get_assigned_defect(
    db: Session, user_id: UUID, defect_id: UUID
) -> AssignedDefectDetail:
    row = db.execute(
        assigned_defects_query(user_id).where(Defect.id == defect_id)
    ).first()
    if row is None:
        # Not (or no longer) assigned to this contractor: reveal nothing.
        raise HTTPException(404, "Defect not found")

    return AssignedDefectDetail(
        **to_item(*row).model_dump(),
        assignment_id=row[1].id,
        contractor_id=user_id,
        history=[
            HistoryEntry(
                sequence_no=event.sequence_no,
                previous_status=event.previous_status,
                new_status=event.new_status,
                actor_name=actor_name,
                changed_at=event.changed_at,
                submission_id=event.submission_id,
                attempt_no=attempt.attempt_no if attempt else None,
                rejection_reason=attempt.rejection_reason
                if attempt and event.new_status == DefectStatus.REJECTED
                else None,
            )
            for event, actor_name, attempt in history_with_actor_names(db, defect_id)
        ],
    )
