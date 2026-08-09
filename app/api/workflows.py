from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas.workflow import (
    TopicSelectRequest,
    WorkflowResponse,
    WorkflowStartRequest,
)
from app.workflows.graph import (
    WorkflowConflictError,
    WorkflowEngine,
    WorkflowExecutionError,
    WorkflowNotFoundError,
    get_workflow_engine,
)

router = APIRouter(prefix="/projects", tags=["workflows"])


@router.post(
    "/{project_id}/workflow/start",
    response_model=WorkflowResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_workflow(
    project_id: str,
    request: WorkflowStartRequest,
    engine: WorkflowEngine = Depends(get_workflow_engine),
) -> WorkflowResponse:
    try:
        return engine.start(project_id, request)
    except Exception as exc:
        raise _workflow_http_error(exc) from exc


@router.get("/{project_id}/workflow", response_model=WorkflowResponse)
def get_workflow(
    project_id: str,
    engine: WorkflowEngine = Depends(get_workflow_engine),
) -> WorkflowResponse:
    try:
        return engine.get_workflow(project_id)
    except Exception as exc:
        raise _workflow_http_error(exc) from exc


@router.post("/{project_id}/topic/select", response_model=WorkflowResponse)
def select_topic(
    project_id: str,
    request: TopicSelectRequest,
    engine: WorkflowEngine = Depends(get_workflow_engine),
) -> WorkflowResponse:
    try:
        return engine.select_topic(project_id, request.topic_id)
    except Exception as exc:
        raise _workflow_http_error(exc) from exc


def _workflow_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, WorkflowNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, WorkflowConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, WorkflowExecutionError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Workflow operation failed",
    )
