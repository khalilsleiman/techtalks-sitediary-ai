from fastapi import Request
from fastapi.responses import JSONResponse


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        self.status = status
        self.code = code
        self.message = message
        self.field = field


def response_for_problem(request: Request, error: Problem) -> JSONResponse:
    detail = {"code": error.code, "message": error.message}
    if error.field:
        detail["field"] = error.field
    return JSONResponse(
        {"success": False, "error": detail}, status_code=error.status, headers={"Cache-Control": "no-store"}
    )
