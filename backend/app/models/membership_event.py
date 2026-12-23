from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.project_member import ProjectMember


class MembershipEvent(Base):
    __tablename__ = "membership_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "user_id"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["project_id", "actor_id"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "role IN ('engineer','contractor') AND (previous_role IS NULL OR previous_role IN ('engineer','contractor'))",
            name="ck_membership_event_roles",
        ),
        CheckConstraint(
            "action IN ('added','reactivated','role_changed','deactivated')",
            name="ck_membership_event_action",
        ),
    )
    project_id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[UUID]
    action: Mapped[str] = mapped_column(Text)
    previous_role: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


def record_membership(
    db,
    member: ProjectMember,
    actor_id: UUID,
    action: str,
    previous_role: str | None = None,
):
    db.add(
        MembershipEvent(
            project_id=member.project_id,
            user_id=member.user_id,
            actor_id=actor_id,
            version=member.version,
            action=action,
            previous_role=previous_role,
            role=member.role,
        )
    )
    db.flush()
