from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.contractor_dashboard import AssignedDefect, AssignedDefectDetail
from app.services.contractor_dashboard import (
    get_assigned_defect,
    list_assigned_defects,
)
from app.services.workflow import DefectStatus


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/me/assigned-defects",
    tags=["Contractor dashboard"],
    dependencies=[Depends(prevent_caching)],
)
Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("", response_model=list[AssignedDefect])
def my_assigned_defects(
    db: Database,
    user: CurrentUser,
    status: Annotated[DefectStatus | None, Query()] = None,
    project_id: Annotated[UUID | None, Query()] = None,
):
    # An empty list is a normal 200; the page shows its empty state.
    return list_assigned_defects(db, user.id, status=status, project_id=project_id)


@router.get("/{defect_id}", response_model=AssignedDefectDetail)
def my_assigned_defect(defect_id: UUID, db: Database, user: CurrentUser):
    return get_assigned_defect(db, user.id, defect_id)
