from fastapi import APIRouter, Depends

from app.api.workflows import _workflow_http_error
from app.schemas.workflow import ReviewRejectRequest, ReviewResponse, WorkflowResponse
from app.workflows.graph import WorkflowEngine, get_workflow_engine

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("/{review_id}", response_model=ReviewResponse)
def get_review(
    review_id: str,
    engine: WorkflowEngine = Depends(get_workflow_engine),
) -> ReviewResponse:
    try:
        return engine.get_review(review_id)
    except Exception as exc:
        raise _workflow_http_error(exc) from exc


@router.post("/{review_id}/approve", response_model=WorkflowResponse)
def approve_review(
    review_id: str,
    engine: WorkflowEngine = Depends(get_workflow_engine),
) -> WorkflowResponse:
    try:
        return engine.approve_review(review_id)
    except Exception as exc:
        raise _workflow_http_error(exc) from exc


@router.post("/{review_id}/reject", response_model=WorkflowResponse)
def reject_review(
    review_id: str,
    request: ReviewRejectRequest,
    engine: WorkflowEngine = Depends(get_workflow_engine),
) -> WorkflowResponse:
    try:
        return engine.reject_review(
            review_id,
            rejection_type=request.rejection_type,
            feedback=request.feedback,
        )
    except Exception as exc:
        raise _workflow_http_error(exc) from exc
