from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.schemas.ai import StructuredDraft


class ArtifactType(StrEnum):
    XIAOHONGSHU = "xiaohongshu"
    WECHAT = "wechat"
    CARD_PLAN = "card_plan"
    EXPORT_ZIP = "export_zip"


class CitationResponse(BaseModel):
    chunk_id: str
    claim_text: str
    document_title: str
    source_name: str
    source_location: str
    excerpt: str


class DraftVersionResponse(BaseModel):
    id: str
    project_id: str
    version_number: int
    risk_level: str
    status: str
    created_at: datetime
    draft: StructuredDraft
    citations: list[CitationResponse]


class ArtifactResponse(BaseModel):
    id: str
    project_id: str
    draft_version_id: str
    artifact_type: ArtifactType
    file_path: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
