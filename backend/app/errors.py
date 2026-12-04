"""Error format shared by all endpoints (TDD 5.2 common failures).

Every error body looks like:
    {"success": false, "error": {"code": "...", "message": "...", "field": "..."}}
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field = field


def not_found() -> ApiError:
    # Same answer whether the record is missing or just hidden from this user,
    # so nothing about other people's defects is revealed.
    return ApiError(404, "NOT_FOUND", "Record unavailable.")


def _error_body(code: str, message: str, field: str | None) -> dict[str, object]:
    return {"success": False, "error": {"code": code, "message": message, "field": field}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(exc.code, exc.message, exc.field),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first = errors[0] if errors else {}
        loc = [str(part) for part in first.get("loc", [])]
        field = loc[-1] if loc else None
        message = str(first.get("msg", "Invalid request."))
        # A bad path ID or a missing/invalid Idempotency-Key is a malformed
        # request (400); a bad body or query field is a validation error (422).
        if loc and loc[0] in ("path", "header"):
            return JSONResponse(status_code=400, content=_error_body("INVALID_REQUEST", message, field))
        return JSONResponse(status_code=422, content=_error_body("VALIDATION_ERROR", message, field))
