from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.assignments import router as assignments_router
from app.api.auth import router as auth_router
from app.api.contractor_dashboard import router as contractor_dashboard_router
from app.api.defects import defect_router
from app.api.defects import router as defects_router
from app.api.history import router as history_router
from app.api.members import router as members_router
from app.api.projects import router as projects_router
from app.api.repairs import router as repairs_router
from app.api.reports import router as reports_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="SiteDiary AI API",
    version="0.1.0",
)


class NoStoreMiddleware:
    """Cover errors and other responses without buffering uploads or downloads."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_response(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, send_response)


# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ],
    allow_headers=[
        "Content-Type",
        "X-CSRF-Token",
        "X-Request-ID",
        "Idempotency-Key",
    ],
    expose_headers=[
        "X-CSRF-Token",
    ],
)

# External rewrites can pass upstream headers through unchanged.
app.add_middleware(NoStoreMiddleware)

# API routers
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(members_router)
app.include_router(defects_router)
app.include_router(defect_router)
app.include_router(assignments_router)
app.include_router(contractor_dashboard_router)
app.include_router(history_router)
app.include_router(reports_router)
app.include_router(repairs_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
