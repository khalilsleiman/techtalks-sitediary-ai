from enum import StrEnum


class DefectStatus(StrEnum):
    DRAFT = "Draft"
    APPROVED = "Approved"
    ASSIGNED = "Assigned"
    REPAIR_SUBMITTED = "Repair submitted"
    REJECTED = "Rejected"
    CLOSED = "Closed"


class ProjectRole(StrEnum):
    ENGINEER = "engineer"
    CONTRACTOR = "contractor"


ALLOWED_TRANSITIONS: dict[tuple[DefectStatus | None, DefectStatus], ProjectRole] = {
    (None, DefectStatus.DRAFT): ProjectRole.ENGINEER,
    (DefectStatus.DRAFT, DefectStatus.APPROVED): ProjectRole.ENGINEER,
    (DefectStatus.APPROVED, DefectStatus.ASSIGNED): ProjectRole.ENGINEER,
    (DefectStatus.ASSIGNED, DefectStatus.REPAIR_SUBMITTED): ProjectRole.CONTRACTOR,
    (DefectStatus.REJECTED, DefectStatus.REPAIR_SUBMITTED): ProjectRole.CONTRACTOR,
    (DefectStatus.REPAIR_SUBMITTED, DefectStatus.REJECTED): ProjectRole.ENGINEER,
    (DefectStatus.REPAIR_SUBMITTED, DefectStatus.CLOSED): ProjectRole.ENGINEER,
}


class TransitionError(Exception):

    code: str = "INVALID_STATE"
    http_status: int = 409


class InvalidTransitionError(TransitionError):

    code = "INVALID_STATE"
    http_status = 409


class ForbiddenTransitionError(TransitionError):

    code = "FORBIDDEN"
    http_status = 403


def check_transition(
    current: DefectStatus | None,
    new: DefectStatus,
    role: ProjectRole,
) -> None:

    required_role = ALLOWED_TRANSITIONS.get((current, new))
    if required_role is None:
        raise InvalidTransitionError(f"Cannot change status from {current} to {new}.")
    if role != required_role:
        raise ForbiddenTransitionError(
            f"Only a project {required_role} can change status from {current} to {new}."
        )
