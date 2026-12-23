from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, get_current_user_for_write
from app.models.user import User
from app.schemas.assignment import (
    AssignmentRequest,
    AssignmentResponse,
    ContractorOption,
    CurrentAssignment,
)
from app.services.defect_assignment import (
    assign_defect,
    list_contractors,
    read_current_assignment,
)


def prevent_caching(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(tags=["Assignments"], dependencies=[Depends(prevent_caching)])
Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post("/defects/{defect_id}/assignment")
def assign(
    defect_id: UUID,
    data: AssignmentRequest,
    db: Database,
    user: Annotated[User, Depends(get_current_user_for_write)],
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> AssignmentResponse:
    return assign_defect(db, defect_id, user.id, key, data)


@router.get("/projects/{project_id}/contractors", response_model=list[ContractorOption])
def contractors(project_id: UUID, db: Database, user: CurrentUser):
    return list_contractors(db, project_id, user.id)


@router.get("/projects/{project_id}/defects/{defect_id}/assignment")
def get_assignment(
    project_id: UUID, defect_id: UUID, db: Database, user: CurrentUser
) -> CurrentAssignment:
    return read_current_assignment(db, project_id, defect_id, user.id)
