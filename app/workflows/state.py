from typing import Any, TypedDict


class WorkflowState(TypedDict):
    thread_id: str
    project_id: str
    selected_topic: dict[str, Any] | None
    chunk_ids: list[str]
    draft_version_id: str | None
    review_task_id: str | None
    review_decision: str | None
    review_feedback: str | None
    revision_count: int
    current_step: str
    last_error: str | None
