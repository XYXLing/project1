from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Species(StrEnum):
    CAT = "cat"
    DOG = "dog"


class LifeStage(StrEnum):
    YOUNG = "young"
    ADULT = "adult"
    SENIOR = "senior"


class KnowledgeDocumentResponse(BaseModel):
    id: str
    title: str
    file_path: str
    species: Species
    life_stage: LifeStage
    source_name: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
