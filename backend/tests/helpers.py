"""Shared test helpers."""

import uuid

CSRF_TOKEN = "test-csrf-token"


def write_headers(key: uuid.UUID | None = None) -> dict[str, str]:
    """Headers every data-changing request needs."""
    return {"Idempotency-Key": str(key or uuid.uuid4()), "X-CSRF-Token": CSRF_TOKEN}
