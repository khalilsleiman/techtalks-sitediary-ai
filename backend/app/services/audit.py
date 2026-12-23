import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.defect import Defect
from app.models.defect_status_history import DefectStatusHistory
from app.services.workflow import (
    DefectStatus,
    InvalidTransitionError,
    ProjectRole,
    check_transition,
)


def record_creation(
    session: Session,
    defect,
    actor_id: uuid.UUID,
    actor_role: ProjectRole,
) -> DefectStatusHistory:
    check_transition(None, DefectStatus.DRAFT, actor_role)

    event = DefectStatusHistory(
        defect_id=defect.id,
        sequence_no=1,
        previous_status=None,
        new_status=DefectStatus.DRAFT.value,
        actor_id=actor_id,
    )
    session.add(event)
    session.flush()
    return event


def record_transition(
    session: Session,
    defect,
    new_status: DefectStatus,
    actor_id: uuid.UUID,
    actor_role: ProjectRole,
    submission_id: uuid.UUID | None = None,
) -> DefectStatusHistory:
    current = DefectStatus(defect.status)
    check_transition(current, new_status, actor_role)

    # Serialize sequence allocation even for callers outside approval/assignment.
    # Read only workflow fields so pending description edits remain intact.
    status, version = session.execute(
        select(Defect.status, Defect.version)
        .where(Defect.id == defect.id)
        .with_for_update()
    ).one()
    if (status, version) != (defect.status, defect.version):
        raise InvalidTransitionError("The defect has changed. Reload before retrying.")
    if (
        new_status
        in {DefectStatus.REPAIR_SUBMITTED, DefectStatus.REJECTED, DefectStatus.CLOSED}
    ) != (submission_id is not None):
        raise InvalidTransitionError("Repair transitions require an attempt reference.")

    last_sequence = session.scalar(
        select(func.max(DefectStatusHistory.sequence_no)).where(
            DefectStatusHistory.defect_id == defect.id
        )
    )
    event = DefectStatusHistory(
        defect_id=defect.id,
        sequence_no=(last_sequence or 0) + 1,
        previous_status=current.value,
        new_status=new_status.value,
        actor_id=actor_id,
        submission_id=submission_id,
    )

    defect.status = new_status.value
    defect.version = defect.version + 1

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
