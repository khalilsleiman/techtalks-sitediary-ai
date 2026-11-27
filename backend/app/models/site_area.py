import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Text,
    UniqueConstraint,
    true,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SiteArea(Base):
    __tablename__ = "site_areas"

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "id",
            name="uq_site_areas_project_id_id",
        ),
        CheckConstraint(
            "length(btrim(building)) > 0",
            name="ck_site_areas_building_nonblank",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )

    building: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    floor: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    room: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    grid_line: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    active: Mapped[bool] = mapped_column(
        Boolean,
        server_default=true(),
        nullable=False,
    )
