from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.content import Artifact, DraftVersion
from app.models.project import ContentProject
from app.schemas.artifact import ArtifactResponse, DraftVersionResponse
from app.services.artifact_service import (
    ArtifactService,
    ArtifactServiceError,
    build_draft_response,
)
from app.workflows.graph import WorkflowEngine, get_workflow_engine

router = APIRouter(prefix="/projects", tags=["artifacts"])


def get_artifact_service(
    engine: Annotated[WorkflowEngine, Depends(get_workflow_engine)],
) -> ArtifactService:
    return engine.artifact_service


def require_project(db: Session, project_id: str) -> None:
    if db.get(ContentProject, project_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


@router.get("/{project_id}/drafts", response_model=list[DraftVersionResponse])
def list_drafts(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[DraftVersionResponse]:
    require_project(db, project_id)
    drafts = db.scalars(
        select(DraftVersion)
        .where(DraftVersion.project_id == project_id)
        .order_by(DraftVersion.version_number)
    )
    return [build_draft_response(db, draft) for draft in drafts]


@router.get("/{project_id}/artifacts", response_model=list[ArtifactResponse])
def list_artifacts(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[Artifact]:
    require_project(db, project_id)
    return list(
        db.scalars(
            select(Artifact)
            .where(Artifact.project_id == project_id)
            .order_by(Artifact.created_at, Artifact.artifact_type)
        )
    )


@router.post("/{project_id}/export", response_class=FileResponse)
def export_project(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    artifact_service: Annotated[ArtifactService, Depends(get_artifact_service)],
) -> FileResponse:
    require_project(db, project_id)
    try:
        export_path = artifact_service.export_project(db, project_id)
    except ArtifactServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return FileResponse(
        export_path,
        media_type="application/zip",
        filename=export_path.name,
    )
