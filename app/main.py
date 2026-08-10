from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.artifacts import router as artifacts_router
from app.api.knowledge import router as knowledge_router
from app.api.projects import router as projects_router
from app.api.reviews import router as reviews_router
from app.api.ui import router as ui_router
from app.api.workflows import router as workflows_router
from app.core.config import settings

app = FastAPI(title="Pet Content Platform")
app.mount("/static", StaticFiles(directory=settings.static_dir), name="static")
app.include_router(ui_router)
app.include_router(knowledge_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(workflows_router, prefix="/api/v1")
app.include_router(reviews_router, prefix="/api/v1")
app.include_router(artifacts_router, prefix="/api/v1")


@app.get("/api/v1/health")
def health_check() -> dict[str, str]:
    """Return the service health status."""
    return {"status": "ok"}
