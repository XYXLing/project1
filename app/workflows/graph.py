import asyncio
import json
import sqlite3
from functools import lru_cache
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.content import Citation, DraftVersion
from app.models.project import ContentProject
from app.models.workflow import ReviewTask, WorkflowRun
from app.providers.base import AIProvider, InsufficientEvidenceError
from app.providers.factory import create_ai_provider
from app.schemas.ai import TopicCandidate, TopicContext
from app.schemas.workflow import (
    RejectionType,
    ReviewDecision,
    ReviewResponse,
    WorkflowResponse,
    WorkflowStartRequest,
    WorkflowStatus,
)
from app.services.artifact_service import ArtifactService
from app.services.content_service import ContentService
from app.services.draft_validation import REQUIRED_DISCLAIMER
from app.services.knowledge_service import KnowledgeService
from app.workflows.state import WorkflowState


class WorkflowError(ValueError):
    """Base workflow error."""


class WorkflowNotFoundError(WorkflowError):
    """Raised when a project, workflow, or review cannot be found."""


class WorkflowConflictError(WorkflowError):
    """Raised when an action does not match the current workflow state."""


class WorkflowExecutionError(WorkflowError):
    """Raised when a workflow node cannot complete."""


class WorkflowEngine:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        provider: AIProvider,
        knowledge_service: KnowledgeService,
        artifact_service: ArtifactService,
        checkpointer: BaseCheckpointSaver[Any],
        checkpoint_connection: sqlite3.Connection | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.provider = provider
        self.knowledge_service = knowledge_service
        self.artifact_service = artifact_service
        self.checkpointer = checkpointer
        self._checkpoint_connection = checkpoint_connection
        self.graph = self._build_graph()

    def _build_graph(self):  # type: ignore[no-untyped-def]
        builder = StateGraph(WorkflowState)
        builder.add_node("create_project", self._create_project)
        builder.add_node("generate_topics", self._generate_topics)
        builder.add_node("wait_for_topic_selection", self._wait_for_topic_selection)
        builder.add_node("retrieve_knowledge", self._retrieve_knowledge)
        builder.add_node("generate_draft", self._generate_draft)
        builder.add_node("validate_draft", self._validate_draft)
        builder.add_node("wait_for_review", self._wait_for_review)
        builder.add_node("handle_review", self._handle_review)
        builder.add_node("generate_artifacts", self._generate_artifacts)
        builder.add_node("complete", self._complete)

        builder.add_edge(START, "create_project")
        builder.add_edge("create_project", "generate_topics")
        builder.add_edge("generate_topics", "wait_for_topic_selection")
        builder.add_edge("wait_for_topic_selection", "retrieve_knowledge")
        builder.add_edge("retrieve_knowledge", "generate_draft")
        builder.add_edge("generate_draft", "validate_draft")
        builder.add_edge("validate_draft", "wait_for_review")
        builder.add_edge("wait_for_review", "handle_review")
        builder.add_conditional_edges(
            "handle_review",
            self._route_after_review,
            {
                "approve": "generate_artifacts",
                "expression": "generate_draft",
                "fact": "retrieve_knowledge",
            },
        )
        builder.add_edge("generate_artifacts", "complete")
        builder.add_edge("complete", END)
        return builder.compile(checkpointer=self.checkpointer)

    def start(
        self,
        project_id: str,
        request: WorkflowStartRequest,
    ) -> WorkflowResponse:
        with self.session_factory() as db:
            project = db.get(ContentProject, project_id)
            if project is None:
                raise WorkflowNotFoundError("Project not found")
            existing = db.scalar(
                select(WorkflowRun).where(WorkflowRun.project_id == project_id)
            )
            if existing is not None:
                raise WorkflowConflictError("Workflow already exists for this project")

            thread_id = str(uuid4())
            run = WorkflowRun(
                thread_id=thread_id,
                project_id=project_id,
                status=WorkflowStatus.RUNNING.value,
                species=request.species.value,
                life_stage=request.life_stage.value,
                seed_terms_json=json.dumps(request.seed_terms, ensure_ascii=False),
                current_step="create_project",
            )
            db.add(run)
            db.commit()

        initial_state: WorkflowState = {
            "thread_id": thread_id,
            "project_id": project_id,
            "selected_topic": None,
            "chunk_ids": [],
            "draft_version_id": None,
            "review_task_id": None,
            "review_decision": None,
            "review_feedback": None,
            "revision_count": 0,
            "current_step": "create_project",
            "last_error": None,
        }
        self._invoke(thread_id, initial_state)
        return self.get_workflow(project_id)

    def get_workflow(self, project_id: str) -> WorkflowResponse:
        with self.session_factory() as db:
            run = db.scalar(
                select(WorkflowRun).where(WorkflowRun.project_id == project_id)
            )
            if run is None:
                raise WorkflowNotFoundError("Workflow not found")
            return self._workflow_response(run)

    def select_topic(self, project_id: str, topic_id: str) -> WorkflowResponse:
        with self.session_factory() as db:
            run = self._run_for_project(db, project_id)
            if run.status != WorkflowStatus.WAITING_TOPIC.value:
                raise WorkflowConflictError(
                    "Workflow is not waiting for topic selection"
                )
            candidates = self._parse_topics(run.topic_candidates_json)
            selected = next(
                (candidate for candidate in candidates if candidate.id == topic_id),
                None,
            )
            if selected is None:
                raise WorkflowConflictError("Topic candidate not found")
            thread_id = run.thread_id

        self._invoke(thread_id, Command(resume=selected.model_dump(mode="json")))
        return self.get_workflow(project_id)

    def approve_review(self, review_id: str) -> WorkflowResponse:
        run, _ = self._prepare_review_action(review_id)
        self._invoke(
            run.thread_id,
            Command(
                resume={
                    "decision": ReviewDecision.APPROVE.value,
                    "feedback": None,
                    "rejection_type": None,
                }
            ),
        )
        return self.get_workflow(run.project_id)

    def reject_review(
        self,
        review_id: str,
        *,
        rejection_type: RejectionType,
        feedback: str,
    ) -> WorkflowResponse:
        run, _ = self._prepare_review_action(review_id)
        self._invoke(
            run.thread_id,
            Command(
                resume={
                    "decision": ReviewDecision.REJECT.value,
                    "feedback": feedback,
                    "rejection_type": rejection_type.value,
                }
            ),
        )
        return self.get_workflow(run.project_id)

    def get_review(self, review_id: str) -> ReviewResponse:
        with self.session_factory() as db:
            review = db.get(ReviewTask, review_id)
            if review is None:
                raise WorkflowNotFoundError("Review not found")
            draft_version = db.get(DraftVersion, review.draft_version_id)
            if draft_version is None:
                raise WorkflowNotFoundError("Draft version not found")
            return ReviewResponse(
                id=review.id,
                project_id=review.project_id,
                workflow_run_id=review.workflow_run_id,
                draft_version_id=review.draft_version_id,
                status=review.status,
                decision=review.decision,
                rejection_type=review.rejection_type,
                feedback=review.feedback,
                draft=ContentService.parse_draft(draft_version),
                created_at=review.created_at,
                updated_at=review.updated_at,
            )

    def checkpoint_next(self, thread_id: str) -> tuple[str, ...]:
        return self.graph.get_state(self._config(thread_id)).next

    def _invoke(self, thread_id: str, input_value: Any) -> None:
        try:
            self.graph.invoke(input_value, self._config(thread_id))
        except Exception as exc:
            self._mark_failed(thread_id, exc)
            if isinstance(exc, WorkflowError):
                raise
            raise WorkflowExecutionError(str(exc)) from exc

    def _create_project(self, state: WorkflowState) -> dict[str, Any]:
        with self.session_factory() as db:
            project = db.get(ContentProject, state["project_id"])
            if project is None:
                raise WorkflowNotFoundError("Project not found")
            project.status = WorkflowStatus.RUNNING.value
            self._update_run(db, state["thread_id"], current_step="create_project")
            db.commit()
        return {"current_step": "create_project"}

    def _generate_topics(self, state: WorkflowState) -> dict[str, Any]:
        with self.session_factory() as db:
            run = self._run_for_thread(db, state["thread_id"])
            context = TopicContext(
                species=run.species,
                life_stage=run.life_stage,
                seed_terms=json.loads(run.seed_terms_json),
            )
            topics = asyncio.run(self.provider.generate_topics(context))
            run.topic_candidates_json = json.dumps(
                [topic.model_dump(mode="json") for topic in topics],
                ensure_ascii=False,
            )
            run.current_step = "generate_topics"
            db.commit()
        return {"current_step": "generate_topics"}

    def _wait_for_topic_selection(self, state: WorkflowState) -> dict[str, Any]:
        with self.session_factory() as db:
            run = self._run_for_thread(db, state["thread_id"])
            run.status = WorkflowStatus.WAITING_TOPIC.value
            run.current_step = "wait_for_topic_selection"
            project = db.get(ContentProject, state["project_id"])
            assert project is not None
            project.status = WorkflowStatus.WAITING_TOPIC.value
            db.commit()

        selected_value = interrupt({"type": "topic_selection"})
        selected = TopicCandidate.model_validate(selected_value)

        with self.session_factory() as db:
            run = self._run_for_thread(db, state["thread_id"])
            candidate_ids = {
                topic.id for topic in self._parse_topics(run.topic_candidates_json)
            }
            if selected.id not in candidate_ids:
                raise WorkflowConflictError("Selected topic is not a candidate")
            run.selected_topic_json = selected.model_dump_json()
            run.status = WorkflowStatus.RUNNING.value
            project = db.get(ContentProject, state["project_id"])
            assert project is not None
            project.selected_topic = selected.model_dump_json()
            project.status = WorkflowStatus.RUNNING.value
            db.commit()
        return {
            "selected_topic": selected.model_dump(mode="json"),
            "current_step": "wait_for_topic_selection",
        }

    def _retrieve_knowledge(self, state: WorkflowState) -> dict[str, Any]:
        selected = TopicCandidate.model_validate(state["selected_topic"])
        with self.session_factory() as db:
            results = self.knowledge_service.search(
                db,
                query=selected.title,
                species=selected.species.value,
                life_stage=selected.life_stage.value,
            )
            if not results:
                raise InsufficientEvidenceError(
                    "No matching knowledge evidence for the selected topic"
                )
            chunk_ids = [result.chunk_id for result in results]
            run = self._run_for_thread(db, state["thread_id"])
            run.chunk_ids_json = json.dumps(chunk_ids)
            run.current_step = "retrieve_knowledge"
            db.commit()
        return {"chunk_ids": chunk_ids, "current_step": "retrieve_knowledge"}

    def _generate_draft(self, state: WorkflowState) -> dict[str, Any]:
        selected = TopicCandidate.model_validate(state["selected_topic"])
        with self.session_factory() as db:
            content_service = ContentService(self.provider)
            draft_version = asyncio.run(
                content_service.generate_draft_version(
                    db,
                    project_id=state["project_id"],
                    topic=selected,
                    chunk_ids=state["chunk_ids"],
                )
            )
            run = self._run_for_thread(db, state["thread_id"])
            run.draft_version_id = draft_version.id
            run.current_step = "generate_draft"
            db.commit()
        return {
            "draft_version_id": draft_version.id,
            "current_step": "generate_draft",
        }

    def _validate_draft(self, state: WorkflowState) -> dict[str, Any]:
        with self.session_factory() as db:
            draft_version = db.get(DraftVersion, state["draft_version_id"])
            if draft_version is None:
                raise WorkflowExecutionError("Draft version not found")
            draft = ContentService.parse_draft(draft_version)
            if REQUIRED_DISCLAIMER not in draft.disclaimer:
                raise WorkflowExecutionError("Draft disclaimer validation failed")
            citation = db.scalar(
                select(Citation).where(Citation.draft_version_id == draft_version.id)
            )
            if citation is None:
                raise WorkflowExecutionError("Draft citation validation failed")

            run = self._run_for_thread(db, state["thread_id"])
            review = ReviewTask(
                project_id=state["project_id"],
                workflow_run_id=run.id,
                draft_version_id=draft_version.id,
                status="pending",
            )
            db.add(review)
            db.flush()
            run.review_task_id = review.id
            run.current_step = "validate_draft"
            db.commit()
        return {
            "review_task_id": review.id,
            "review_decision": None,
            "review_feedback": None,
            "current_step": "validate_draft",
        }

    def _wait_for_review(self, state: WorkflowState) -> dict[str, Any]:
        with self.session_factory() as db:
            run = self._run_for_thread(db, state["thread_id"])
            run.status = WorkflowStatus.WAITING_REVIEW.value
            run.current_step = "wait_for_review"
            project = db.get(ContentProject, state["project_id"])
            assert project is not None
            project.status = WorkflowStatus.WAITING_REVIEW.value
            db.commit()

        review_value = interrupt(
            {"type": "review", "review_task_id": state["review_task_id"]}
        )
        if not isinstance(review_value, dict):
            raise WorkflowConflictError("Invalid review resume value")
        decision = ReviewDecision(review_value.get("decision"))
        feedback = review_value.get("feedback")
        rejection_type_value = review_value.get("rejection_type")

        with self.session_factory() as db:
            run = self._run_for_thread(db, state["thread_id"])
            review = db.get(ReviewTask, state["review_task_id"])
            if review is None:
                raise WorkflowNotFoundError("Review not found")
            review.decision = decision.value
            review.feedback = feedback
            if decision == ReviewDecision.APPROVE:
                review.status = "approved"
                review.rejection_type = None
            else:
                rejection_type = RejectionType(rejection_type_value)
                review.status = "rejected"
                review.rejection_type = rejection_type.value
            run.status = WorkflowStatus.RUNNING.value
            db.commit()
        return {
            "review_decision": decision.value,
            "review_feedback": feedback,
            "current_step": "wait_for_review",
        }

    def _handle_review(self, state: WorkflowState) -> dict[str, Any]:
        with self.session_factory() as db:
            review = db.get(ReviewTask, state["review_task_id"])
            if review is None or review.decision != state["review_decision"]:
                raise WorkflowConflictError("Review decision is inconsistent")
            draft_version = db.get(DraftVersion, state["draft_version_id"])
            assert draft_version is not None
            run = self._run_for_thread(db, state["thread_id"])

            revision_count = state["revision_count"]
            if review.decision == ReviewDecision.APPROVE.value:
                draft_version.status = "approved"
            else:
                draft_version.status = "rejected"
                revision_count += 1
            run.revision_count = revision_count
            run.current_step = "handle_review"
            db.commit()
        return {
            "revision_count": revision_count,
            "current_step": "handle_review",
        }

    def _route_after_review(self, state: WorkflowState) -> str:
        if state["review_decision"] == ReviewDecision.APPROVE.value:
            return "approve"
        with self.session_factory() as db:
            review = db.get(ReviewTask, state["review_task_id"])
            if review is None or review.rejection_type is None:
                raise WorkflowConflictError("Rejected review has no rejection type")
            return RejectionType(review.rejection_type).value

    def _generate_artifacts(self, state: WorkflowState) -> dict[str, Any]:
        with self.session_factory() as db:
            draft_version_id = state["draft_version_id"]
            if draft_version_id is None:
                raise WorkflowExecutionError("Draft version not found")
            asyncio.run(
                self.artifact_service.generate_for_draft(
                    db,
                    project_id=state["project_id"],
                    draft_version_id=draft_version_id,
                )
            )
            self._update_run(
                db,
                state["thread_id"],
                current_step="generate_artifacts",
            )
            db.commit()
        return {"current_step": "generate_artifacts"}

    def _complete(self, state: WorkflowState) -> dict[str, Any]:
        with self.session_factory() as db:
            run = self._run_for_thread(db, state["thread_id"])
            run.status = WorkflowStatus.COMPLETED.value
            run.current_step = "complete"
            project = db.get(ContentProject, state["project_id"])
            assert project is not None
            project.status = WorkflowStatus.COMPLETED.value
            db.commit()
        return {"current_step": "complete"}

    def _prepare_review_action(self, review_id: str) -> tuple[WorkflowRun, ReviewTask]:
        with self.session_factory() as db:
            review = db.get(ReviewTask, review_id)
            if review is None:
                raise WorkflowNotFoundError("Review not found")
            run = db.get(WorkflowRun, review.workflow_run_id)
            if run is None:
                raise WorkflowNotFoundError("Workflow not found")
            if review.status != "pending" or run.review_task_id != review.id:
                raise WorkflowConflictError("Review is not pending")
            if run.status != WorkflowStatus.WAITING_REVIEW.value:
                raise WorkflowConflictError("Workflow is not waiting for review")
            db.expunge(run)
            db.expunge(review)
            return run, review

    def _mark_failed(self, thread_id: str, exc: Exception) -> None:
        with self.session_factory() as db:
            run = db.scalar(
                select(WorkflowRun).where(WorkflowRun.thread_id == thread_id)
            )
            if run is None:
                return
            run.status = WorkflowStatus.FAILED.value
            run.last_error = str(exc)
            project = db.get(ContentProject, run.project_id)
            if project is not None:
                project.status = WorkflowStatus.FAILED.value
            db.commit()

    @staticmethod
    def _config(thread_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread_id}}

    @staticmethod
    def _parse_topics(value: str) -> list[TopicCandidate]:
        return [TopicCandidate.model_validate(item) for item in json.loads(value)]

    @staticmethod
    def _workflow_response(run: WorkflowRun) -> WorkflowResponse:
        return WorkflowResponse(
            thread_id=run.thread_id,
            project_id=run.project_id,
            status=run.status,
            current_step=run.current_step,
            topic_candidates=WorkflowEngine._parse_topics(run.topic_candidates_json),
            selected_topic=(
                TopicCandidate.model_validate_json(run.selected_topic_json)
                if run.selected_topic_json
                else None
            ),
            chunk_ids=json.loads(run.chunk_ids_json),
            draft_version_id=run.draft_version_id,
            review_task_id=run.review_task_id,
            revision_count=run.revision_count,
            last_error=run.last_error,
        )

    @staticmethod
    def _run_for_project(db: Session, project_id: str) -> WorkflowRun:
        run = db.scalar(select(WorkflowRun).where(WorkflowRun.project_id == project_id))
        if run is None:
            raise WorkflowNotFoundError("Workflow not found")
        return run

    @staticmethod
    def _run_for_thread(db: Session, thread_id: str) -> WorkflowRun:
        run = db.scalar(select(WorkflowRun).where(WorkflowRun.thread_id == thread_id))
        if run is None:
            raise WorkflowNotFoundError("Workflow not found")
        return run

    @staticmethod
    def _update_run(
        db: Session,
        thread_id: str,
        *,
        current_step: str,
    ) -> WorkflowRun:
        run = WorkflowEngine._run_for_thread(db, thread_id)
        run.current_step = current_step
        return run


@lru_cache
def get_workflow_engine() -> WorkflowEngine:
    connection = sqlite3.connect(settings.checkpoint_db_path, check_same_thread=False)
    checkpointer = SqliteSaver(connection)
    provider = create_ai_provider()
    return WorkflowEngine(
        SessionLocal,
        provider=provider,
        knowledge_service=KnowledgeService(settings.knowledge_dir),
        artifact_service=ArtifactService(
            provider,
            generated_dir=settings.generated_dir,
            export_dir=settings.export_dir,
            template_dir=settings.template_dir,
        ),
        checkpointer=checkpointer,
        checkpoint_connection=connection,
    )
