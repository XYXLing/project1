from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.knowledge import LifeStage, Species


class RiskLevel(StrEnum):
    LOW = "low"
    HIGH = "high"


class TopicContext(BaseModel):
    species: Species
    life_stage: LifeStage
    seed_terms: list[str] = Field(default_factory=list)


class TopicCandidate(BaseModel):
    id: str
    title: str
    reason: str
    species: Species
    life_stage: LifeStage


class EvidenceItem(BaseModel):
    chunk_id: str
    content: str
    species: Species
    life_stage: LifeStage
    document_title: str
    source_name: str
    source_location: str


class Claim(BaseModel):
    text: str
    chunk_ids: list[str] = Field(default_factory=list)


class StructuredDraft(BaseModel):
    title: str
    summary: str
    target_species: Species
    life_stage: LifeStage
    problem_overview: str
    possible_causes: list[str]
    checklist: list[str]
    seek_vet_signals: list[str]
    common_mistakes: list[str]
    conclusion: str
    disclaimer: str
    risk_level: RiskLevel
    claims: list[Claim]


class CardItem(BaseModel):
    order: int
    title: str
    body: str
    is_cover: bool = False


class CardPlan(BaseModel):
    cards: list[CardItem]
