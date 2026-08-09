from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.ai import StructuredDraft, TopicCandidate
from app.schemas.knowledge import LifeStage, Species


class WorkflowStatus(StrEnum):
    RUNNING = "running"
    WAITING_TOPIC = "waiting_topic"
    WAITING_REVIEW = "waiting_review"
    COMPLETED = "completed"
    FAILED = "failed"


class ReviewDecision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class RejectionType(StrEnum):
    EXPRESSION = "expression"
    FACT = "fact"


class WorkflowStartRequest(BaseModel):
    species: Species
    life_stage: LifeStage
    seed_terms: list[str] = Field(default_factory=list, max_length=10)


class TopicSelectRequest(BaseModel):
    topic_id: str


class ReviewRejectRequest(BaseModel):
    rejection_type: RejectionType
    feedback: str = Field(min_length=1, max_length=2000)


class WorkflowResponse(BaseModel):
    thread_id: str
    project_id: str
    status: WorkflowStatus
    current_step: str
    topic_candidates: list[TopicCandidate]
    selected_topic: TopicCandidate | None
    chunk_ids: list[str]
    draft_version_id: str | None
    review_task_id: str | None
    revision_count: int
    last_error: str | None


class ReviewResponse(BaseModel):
    id: str
    project_id: str
    workflow_run_id: str
    draft_version_id: str
    status: str
    decision: ReviewDecision | None
    rejection_type: RejectionType | None
    feedback: str | None
    draft: StructuredDraft
    created_at: datetime
    updated_at: datetime
