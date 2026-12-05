from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import (
    require_active_project,
    require_project_engineer,
    require_project_member,
)
from app.models.site_area import SiteArea
from app.models.user import User
from app.schemas.site_area import (
    SiteAreaCreate,
    SiteAreaResponse,
)
from app.services.idempotency_service import (
    complete_request,
    generate_payload_hash,
    reserve_request,
)


def create_site_area(
    db: Session,
    user: User,
    project_id: UUID,
    data: SiteAreaCreate,
    request_id: UUID,
) -> SiteAreaResponse:
    """Create a site area within an authorized project."""

    try:
        # Verify engineer permissions.
        require_project_engineer(
            db,
            project_id,
            user.id,
            for_update=True,
        )

        # Verify that the project is active.
        require_active_project(
            db,
            project_id,
            for_update=True,
        )

        # Generate a project-specific payload fingerprint.
        payload_hash = generate_payload_hash(
            operation="create_site_area",
            payload={
                "project_id": str(project_id),
                **data.model_dump(mode="json"),
            },
        )

        # Reserve the request or retrieve its previous result.
        existing_result = reserve_request(
            db=db,
            actor_id=user.id,
            request_id=request_id,
            payload_hash=payload_hash,
        )

        if existing_result is not None:
            response = SiteAreaResponse.model_validate(existing_result)

            db.commit()

            return response

        # Create the site area.
        area = SiteArea(
            project_id=project_id,
            building=data.building,
            floor=data.floor,
            room=data.room,
            grid_line=data.grid_line,
            active=True,
        )

        db.add(area)
        db.flush()

        # Build the operation response.
        response = SiteAreaResponse.model_validate(area)

        # Store the successful operation result.
        complete_request(
            db=db,
            actor_id=user.id,
            request_id=request_id,
            result=response.model_dump(mode="json"),
        )

        # Commit the area and receipt together.
        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def list_project_site_areas(
    db: Session,
    user: User,
    project_id: UUID,
) -> list[SiteAreaResponse]:
    """Return site areas belonging to an accessible project."""

    require_project_member(
        db,
        project_id,
        user.id,
    )

    statement = (
        select(SiteArea)
        .where(
            SiteArea.project_id == project_id,
        )
        .order_by(
            SiteArea.building,
            SiteArea.floor,
            SiteArea.room,
            SiteArea.grid_line,
            SiteArea.id,
        )
    )

    areas = db.scalars(statement).all()

    return [SiteAreaResponse.model_validate(area) for area in areas]
