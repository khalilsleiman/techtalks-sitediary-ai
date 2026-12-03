import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RequestReceipt(Base):
    __tablename__ = "request_receipts"

    __table_args__ = (
        CheckConstraint(
            "length(btrim(payload_hash)) > 0",
            name="ck_request_receipts_payload_hash_nonblank",
        ),
    )

    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        primary_key=True,
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
    )

    payload_hash: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    result: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )
