from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.history import HistoryEventResponse
from app.services.history_service import list_defect_history

router = APIRouter(
    prefix="/defects",
    tags=["Defect History"],
)


@router.get(
    "/{defect_id}/history",
    response_model=list[HistoryEventResponse],
)
def get_defect_history(
    defect_id: UUID,
    response: Response,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    """Return the defect's status history, oldest first."""

    response.headers["Cache-Control"] = "no-store"

    return list_defect_history(
        db=db,
        user=user,
        defect_id=defect_id,
    )
