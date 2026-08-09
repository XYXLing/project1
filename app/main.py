from fastapi import FastAPI

app = FastAPI(title="Pet Content Platform")


@app.get("/api/v1/health")
def health_check() -> dict[str, str]:
    """Return the service health status."""
    return {"status": "ok"}
