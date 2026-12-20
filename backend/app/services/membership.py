from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.permissions import require_active_project, require_project_engineer
from app.models.membership_event import record_membership
from app.models.project_member import ProjectMember
from app.models.user import User
from app.schemas.membership import AddMember, DeactivateMember, MemberView, RoleChange
from app.services.defect_visibility import require_no_open_assignments
from app.services.idempotency_service import (
    complete_request,
    generate_payload_hash,
    reserve_request,
)


def view(member: ProjectMember, name: str) -> MemberView:
    return MemberView(
        user_id=member.user_id,
        full_name=name,
        role=member.role,
        active=member.active and member.removed_at is None,
        version=member.version,
    )


def list_members(db: Session, project_id: UUID, actor: UUID) -> list[MemberView]:
    require_project_engineer(db, project_id, actor)
    rows = db.execute(
        select(ProjectMember, User.full_name)
        .join(User, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id)
        .order_by(User.full_name, User.id)
    )
    return [view(member, name) for member, name in rows]


def change_membership(
    db: Session,
    project_id: UUID,
    actor: UUID,
    request_id: UUID,
    data: AddMember | RoleChange | DeactivateMember,
    user_id: UUID | None = None,
) -> MemberView:
    try:
        require_project_engineer(db, project_id, actor, for_update=True)
        require_active_project(db, project_id, for_update=True)
        fingerprint = generate_payload_hash(
            "manage_member",
            {
                "project": str(project_id),
                "user": str(user_id),
                **data.model_dump(mode="json"),
            },
        )
        saved = reserve_request(db, actor, request_id, fingerprint)
        if saved is not None:
            result = MemberView.model_validate(saved)
            db.commit()
            return result

        adding = isinstance(data, AddMember)
        lookup = User.email == data.email if adding else User.id == user_id
        user = db.scalar(
            select(User)
            .where(lookup)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        if not adding and user is None:
            raise HTTPException(404, "Active membership not found.")
        if user is None or (adding and not user.is_active):
            raise HTTPException(404, "No eligible account found.")
        if user.id == actor:
            raise HTTPException(409, "You cannot change your own project membership.")

        # Other write paths lock their own membership before the project.
        # Do not wait for another actor holding that row and waiting on us.
        member = db.scalar(
            select(ProjectMember)
            .where(
                ProjectMember.project_id == project_id, ProjectMember.user_id == user.id
            )
            .with_for_update(nowait=True, key_share=True)
            .execution_options(populate_existing=True)
        )
        active = member is not None and member.active and member.removed_at is None
        previous = member.role if member else None
        if adding:
            if active:
                raise HTTPException(409, "This user is already a member.")
            if member is None:
                member = ProjectMember(
                    project_id=project_id, user_id=user.id, role=data.role, active=True
                )
                db.add(member)
                action = "added"
            else:
                if member.role == "contractor":
                    require_no_open_assignments(db, project_id, user.id)
                member.role = data.role
                member.active = True
                member.removed_at = None
                member.version += 1
                action = "reactivated"
        else:
            if not active:
                raise HTTPException(404, "Active membership not found.")
            if member.version != data.expected_version:
                raise HTTPException(
                    409, "Membership changed. Refresh and review before retrying."
                )
            if member.role == "contractor":
                require_no_open_assignments(db, project_id, user.id)
            if isinstance(data, DeactivateMember):
                if data.active:
                    raise HTTPException(422, "Use the add form to restore a member.")
                member.active = False
                member.removed_at = datetime.now(UTC)
                action = "deactivated"
            else:
                if not user.is_active or member.role == data.role:
                    raise HTTPException(
                        409, "Select a different role for an enabled account."
                    )
                member.role = data.role
                action = "role_changed"
            member.version += 1
        db.flush()
        record_membership(db, member, actor, action, previous)
        result = view(member, user.full_name)
        complete_request(db, actor, request_id, result.model_dump(mode="json"))
        db.commit()
        return result
    except DBAPIError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) in {"55P03", "40P01", "23505"}:
            raise HTTPException(
                409, "Concurrent membership change. Refresh and retry."
            ) from None
        raise
    except Exception:
        db.rollback()
        raise
