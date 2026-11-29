import hashlib
import json
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.errors import Problem
from app.schemas.projects import Area, Project


def reserve(
    conn: Connection, actor: UUID, key: UUID, operation: str, target: UUID | None, body: dict
) -> dict | None:
    payload = json.dumps([operation, str(target), body], sort_keys=True, separators=(",", ":"))
    params = {"actor": actor, "key": key, "hash": hashlib.sha256(payload.encode()).hexdigest()}
    inserted = conn.scalar(
        text("""
        INSERT INTO request_receipts(actor_id,request_id,payload_hash,result)
        VALUES (:actor,:key,:hash,'{}'::jsonb) ON CONFLICT DO NOTHING RETURNING request_id
    """),
        params,
    )
    if inserted is not None:
        return None
    row = (
        conn.execute(
            text("""
        SELECT payload_hash,result FROM request_receipts WHERE actor_id=:actor AND request_id=:key
    """),
            params,
        )
        .mappings()
        .one()
    )
    if row["payload_hash"] != params["hash"]:
        raise Problem(409, "IDEMPOTENCY_CONFLICT", "This request key was already used for different input.")
    return row["result"]


def finish(conn: Connection, actor: UUID, key: UUID, record: Project | Area) -> dict:
    result = {"success": True, "data": record.model_dump(mode="json")}
    conn.execute(
        text("""
        UPDATE request_receipts SET result=CAST(:result AS jsonb) WHERE actor_id=:actor AND request_id=:key
    """),
        {"actor": actor, "key": key, "result": json.dumps(result)},
    )
    return result
