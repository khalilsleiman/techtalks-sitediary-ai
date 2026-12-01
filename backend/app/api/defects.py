from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_csrf
from app.core.permissions import require_project_engineer
from app.models.defect import Defect
from app.models.user import User
from app.schemas.defect import DefectCreate, DefectDetails, DefectEdit
from app.services.defect_service import project_defect, save_defect


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/projects/{project_id}/defects",
    tags=["Defects"],
    dependencies=[Depends(prevent_caching)],
)
Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
RequestID = Annotated[UUID, Header(alias="X-Request-ID")]


@router.post("", status_code=201, dependencies=[Depends(require_csrf)])
def register(
    project_id: UUID,
    data: DefectCreate,
    db: Database,
    user: CurrentUser,
    request_id: RequestID,
) -> DefectDetails:
    return save_defect(db, project_id, user.id, request_id, data)


@router.get("", response_model=list[DefectDetails])
def list_defects(project_id: UUID, db: Database, user: CurrentUser):
    require_project_engineer(db, project_id, user.id)
    return db.scalars(
        select(Defect)
        .where(Defect.project_id == project_id)
        .order_by(Defect.created_at.desc(), Defect.id)
    ).all()


@router.get("/{defect_id}", response_model=DefectDetails)
def get_defect(project_id: UUID, defect_id: UUID, db: Database, user: CurrentUser):
    require_project_engineer(db, project_id, user.id)
    return project_defect(db, project_id, defect_id)


@router.patch("/{defect_id}", dependencies=[Depends(require_csrf)])
def edit_draft(
    project_id: UUID,
    defect_id: UUID,
    data: DefectEdit,
    db: Database,
    user: CurrentUser,
    request_id: RequestID,
) -> DefectDetails:
    return save_defect(db, project_id, user.id, request_id, data, defect_id=defect_id)
