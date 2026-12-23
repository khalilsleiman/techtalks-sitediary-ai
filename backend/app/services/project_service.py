from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import (
    require_project_creation_permission,
    require_project_member,
)
from app.models.membership_event import record_membership
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.user import User
from app.schemas.project import (
    ProjectCreate,
    ProjectCreateResponse,
    ProjectListItem,
    ProjectMembershipResponse,
    ProjectResponse,
)
from app.services.idempotency_service import (
    complete_request,
    generate_payload_hash,
    reserve_request,
)


def create_project(
    db: Session,
    user: User,
    data: ProjectCreate,
    request_id: UUID,
) -> ProjectCreateResponse:
    """Create a project and its initial engineer membership."""

    require_project_creation_permission(user)

    payload_hash = generate_payload_hash(
        operation="create_project",
        payload=data.model_dump(mode="json"),
    )

    try:
        # Reserve the request or retrieve its previous result.
        existing_result = reserve_request(
            db=db,
            actor_id=user.id,
            request_id=request_id,
            payload_hash=payload_hash,
        )

        if existing_result is not None:
            response = ProjectCreateResponse.model_validate(existing_result)

            # Recheck current access before returning stored data.
            require_project_member(
                db=db,
                project_id=response.project.id,
                user_id=user.id,
                for_update=True,
            )

            db.commit()

            return response

        # Create the project.
        project = Project(
            name=data.name,
            created_by=user.id,
            status="active",
        )

        db.add(project)
        db.flush()

        # Create the initial engineer membership.
        membership = ProjectMember(
            project_id=project.id,
            user_id=user.id,
            role="engineer",
            active=True,
        )

        db.add(membership)
        db.flush()

        record_membership(db, membership, user.id, "added")

        # Build the operation response.
        response = ProjectCreateResponse(
            project=ProjectResponse.model_validate(project),
            membership=ProjectMembershipResponse.model_validate(membership),
        )

        # Store the successful operation result.
        complete_request(
            db=db,
            actor_id=user.id,
            request_id=request_id,
            result=response.model_dump(mode="json"),
        )

        # Commit all records in one transaction.
        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def list_user_projects(
    db: Session,
    user: User,
) -> list[ProjectListItem]:
    """Return projects where the user has an active membership."""

    statement = (
        select(Project, ProjectMember.role)
        .join(
            ProjectMember,
            ProjectMember.project_id == Project.id,
        )
        .where(
            ProjectMember.user_id == user.id,
            ProjectMember.active.is_(True),
            ProjectMember.removed_at.is_(None),
        )
        .order_by(
            Project.created_at.desc(),
            Project.id,
        )
    )

    results = db.execute(statement).all()

    return [
        ProjectListItem(
            **ProjectResponse.model_validate(project).model_dump(),
            role=role,
        )
        for project, role in results
    ]
