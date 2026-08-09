from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ProjectStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING_TOPIC = "waiting_topic"
    WAITING_REVIEW = "waiting_review"
    COMPLETED = "completed"
    FAILED = "failed"


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ProjectResponse(BaseModel):
    id: str
    title: str
    status: ProjectStatus
    selected_topic: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
