from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.knowledge import KnowledgeDocument
from app.schemas.knowledge import KnowledgeDocumentResponse, LifeStage, Species
from app.services.knowledge_service import (
    KnowledgeService,
    KnowledgeValidationError,
)

router = APIRouter(prefix="/knowledge/documents", tags=["knowledge"])


def get_knowledge_service() -> KnowledgeService:
    return KnowledgeService(settings.knowledge_dir)


@router.post(
    "",
    response_model=KnowledgeDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(min_length=1, max_length=200)],
    species: Annotated[Species, Form()],
    life_stage: Annotated[LifeStage, Form()],
    source_name: Annotated[str, Form(min_length=1, max_length=200)],
    db: Session = Depends(get_db),
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocument:
    try:
        return await service.ingest_document(
            db,
            file,
            title=title,
            species=species.value,
            life_stage=life_stage.value,
            source_name=source_name,
        )
    except KnowledgeValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("", response_model=list[KnowledgeDocumentResponse])
def list_documents(db: Session = Depends(get_db)) -> list[KnowledgeDocument]:
    statement = select(KnowledgeDocument).order_by(KnowledgeDocument.created_at)
    return list(db.scalars(statement))
