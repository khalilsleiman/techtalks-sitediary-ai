from fastafrom app.errors import register_error_handlers
from app.routers import assignments
app = FastAPI(title="SiteDiary AI API", version="0.1.0")
register_error_handlers(app)
app.include_router(assignments.router)

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
