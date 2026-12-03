from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_csrf
from app.models.user import User
from app.schemas.project import (
    ProjectCreate,
    ProjectCreateResponse,
    ProjectListItem,
)
from app.schemas.site_area import (
    SiteAreaCreate,
    SiteAreaResponse,
)
from app.services.project_service import (
    create_project,
    list_user_projects,
)
from app.services.site_area_service import (
    create_site_area,
    list_project_site_areas,
)

router = APIRouter(
    prefix="/projects",
    tags=["Projects and Site Areas"],
)

RequestID = Annotated[
    UUID,
    Header(alias="X-Request-ID"),
]


@router.get(
    "",
    response_model=list[ProjectListItem],
)
def get_projects(
    response: Response,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    """List projects accessible to the authenticated user."""

    response.headers["Cache-Control"] = "no-store"

    return list_user_projects(
        db=db,
        user=user,
    )


@router.post(
    "",
    response_model=ProjectCreateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def post_project(
    data: ProjectCreate,
    response: Response,
    request_id: RequestID,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    """Create a project and its first engineer membership."""

    response.headers["Cache-Control"] = "no-store"

    return create_project(
        db=db,
        user=user,
        data=data,
        request_id=request_id,
    )


@router.get(
    "/{project_id}/areas",
    response_model=list[SiteAreaResponse],
)
def get_site_areas(
    project_id: UUID,
    response: Response,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    """List site areas within an accessible project."""

    response.headers["Cache-Control"] = "no-store"

    return list_project_site_areas(
        db=db,
        user=user,
        project_id=project_id,
    )


@router.post(
    "/{project_id}/areas",
    response_model=SiteAreaResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def post_site_area(
    project_id: UUID,
    data: SiteAreaCreate,
    response: Response,
    request_id: RequestID,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    """Create a site area within an authorized project."""

    response.headers["Cache-Control"] = "no-store"

    return create_site_area(
        db=db,
        user=user,
        project_id=project_id,
        data=data,
        request_id=request_id,
    )
