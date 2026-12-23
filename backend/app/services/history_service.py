from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.defect_status_history import DefectStatusHistory
from app.models.repair_submission import RepairSubmission
from app.models.user import User
from app.schemas.history import HistoryEventResponse
from app.services.defect_access import get_visible_defect


def history_with_actor_names(
    db: Session,
    defect_id: UUID,
) -> list[tuple[DefectStatusHistory, str, RepairSubmission | None]]:
    """All events of one defect with each actor's name, oldest first.

    Used by the history endpoint and the PDF report. Callers check
    permissions first.
    """

    return list(
        db.execute(
            select(DefectStatusHistory, User.full_name, RepairSubmission)
            .outerjoin(
                RepairSubmission,
                RepairSubmission.id == DefectStatusHistory.submission_id,
            )
            .join(User, User.id == DefectStatusHistory.actor_id)
            .where(DefectStatusHistory.defect_id == defect_id)
            .order_by(DefectStatusHistory.sequence_no)
        ).all()
    )


def list_defect_history(
    db: Session,
    user: User,
    defect_id: UUID,
) -> list[HistoryEventResponse]:
    """Return a defect's status history, oldest first.

    Project engineers and the currently assigned contractor may read it.
    """

    defect, _ = get_visible_defect(db, user, defect_id)

    return [
        HistoryEventResponse(
            sequence_no=event.sequence_no,
            previous_status=event.previous_status,
            new_status=event.new_status,
            actor_id=event.actor_id,
            actor_name=full_name,
            changed_at=event.changed_at,
            submission_id=event.submission_id,
            attempt_no=attempt.attempt_no if attempt else None,
            rejection_reason=attempt.rejection_reason
            if attempt and event.new_status == "Rejected"
            else None,
        )
        for event, full_name, attempt in history_with_actor_names(db, defect.id)
    ]
