from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.defect import Defect
from app.models.user import User
from app.services.photo_storage import PhotoStorage, get_photo_storage
from app.services.report_service import export_defect_pdf, require_report_access

router = APIRouter(
    prefix="/defects",
    tags=["Defect Reports"],
)


def authorized_defect(
    defect_id: UUID,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> Defect:
    return require_report_access(db, user, defect_id)


@router.get(
    "/{defect_id}/report.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def get_defect_report(
    defect: Defect = Depends(authorized_defect),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    storage: PhotoStorage = Depends(get_photo_storage),  # noqa: B008
):
    """Download the individual defect PDF report."""

    reference_code, pdf = export_defect_pdf(
        db=db,
        defect=defect,
        storage=storage,
    )

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{reference_code}.pdf"',
            "Cache-Control": "no-store",
        },
    )
