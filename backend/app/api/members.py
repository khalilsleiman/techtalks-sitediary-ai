from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, get_current_user_for_write
from app.models.user import User
from app.schemas.membership import AddMember, DeactivateMember, MemberView, RoleChange
from app.services.membership import change_membership, list_members


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/projects/{project_id}/members",
    tags=["Project members"],
    dependencies=[Depends(no_store)],
)
DB = Annotated[Session, Depends(get_db)]
WriteUser = Annotated[User, Depends(get_current_user_for_write)]
RequestID = Annotated[UUID, Header(alias="X-Request-ID")]


@router.get("")
def members(
    project_id: UUID, db: DB, user: Annotated[User, Depends(get_current_user)]
) -> list[MemberView]:
    return list_members(db, project_id, user.id)


@router.post("", status_code=201)
def add(
    project_id: UUID, data: AddMember, user: WriteUser, db: DB, request_id: RequestID
) -> MemberView:
    return change_membership(db, project_id, user.id, request_id, data)


@router.patch("/{user_id}")
def update(
    project_id: UUID,
    user_id: UUID,
    data: RoleChange | DeactivateMember,
    user: WriteUser,
    db: DB,
    request_id: RequestID,
) -> MemberView:
    return change_membership(db, project_id, user.id, request_id, data, user_id)
