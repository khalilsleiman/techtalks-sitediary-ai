import hashlib
import json
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.request_receipt import RequestReceipt


def generate_payload_hash(
    operation: str,
    payload: dict[str, Any],
) -> str:
    """Generate a deterministic fingerprint for a request."""

    normalized_payload = json.dumps(
        {
            "operation": operation,
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )

    return hashlib.sha256(normalized_payload.encode()).hexdigest()


def reserve_request(
    db: Session,
    actor_id: UUID,
    request_id: UUID,
    payload_hash: str,
) -> dict[str, Any] | None:
    """Reserve a request or return its previously committed result."""

    statement = (
        insert(RequestReceipt)
        .values(
            actor_id=actor_id,
            request_id=request_id,
            payload_hash=payload_hash,
            result={},
        )
        .on_conflict_do_nothing(
            index_elements=["actor_id", "request_id"],
        )
        .returning(RequestReceipt.request_id)
    )

    inserted_id = db.execute(statement).scalar_one_or_none()

    if inserted_id is not None:
        return None

    receipt = db.scalar(
        select(RequestReceipt)
        .where(
            RequestReceipt.actor_id == actor_id,
            RequestReceipt.request_id == request_id,
        )
        .with_for_update()
    )

    if receipt is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Request receipt unavailable",
        )

    if receipt.payload_hash != payload_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Request ID already used with different input",
        )

    return receipt.result


def complete_request(
    db: Session,
    actor_id: UUID,
    request_id: UUID,
    result: dict[str, Any],
) -> None:
    """Save the successful operation result before commit."""

    receipt = db.get(
        RequestReceipt,
        (actor_id, request_id),
    )

    if receipt is None:
        raise RuntimeError("Request receipt was not reserved")

    receipt.result = result

    db.flush()
