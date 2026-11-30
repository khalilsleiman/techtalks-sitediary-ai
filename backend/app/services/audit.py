import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.defect_status_history import DefectStatusHistory
from app.services.workflow import DefectStatus, ProjectRole, check_transition


def record_transition(
    session: Session,
    defect,  
    new_status: DefectStatus,
    actor_id: uuid.UUID,
    actor_role: ProjectRole,
    submission_id: uuid.UUID | None = None,
) -> DefectStatusHistory:
    current = DefectStatus(defect.status) if defect.status else None
    check_transition(current, new_status, actor_role)

    last_sequence = session.scalar(
        select(func.max(DefectStatusHistory.sequence_no)).where(
            DefectStatusHistory.defect_id == defect.id
        )
    )
    event = DefectStatusHistory(
        defect_id=defect.id,
        sequence_no=(last_sequence or 0) + 1,
        previous_status=current.value if current else None,
        new_status=new_status.value,
        actor_id=actor_id,
        submission_id=submission_id,
    )

    defect.status = new_status.value
    defect.version = 1 if current is None else defect.version + 1

    session.add(event)
    session.flush()  
    return event


def get_history(session: Session, defect_id: uuid.UUID) -> list[DefectStatusHistory]:
    return list(
        session.scalars(
            select(DefectStatusHistory)
            .where(DefectStatusHistory.defect_id == defect_id)
            .order_by(DefectStatusHistory.sequence_no)
        )
    )
