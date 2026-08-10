import sqlite3
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.content import DraftVersion
from app.models.workflow import ReviewTask
from app.providers.fake import FakeAIProvider
from app.schemas.workflow import RejectionType, WorkflowStartRequest
from app.services.artifact_service import ArtifactService
from app.services.knowledge_service import KnowledgeService
from app.workflows.graph import WorkflowEngine
from tests.test_workflow_api import (
    create_project,
    select_first_topic,
    start_workflow,
    upload_cat_knowledge,
)


def test_expression_rejection_keeps_evidence_and_creates_new_version(
    client: TestClient,
    workflow_engine: WorkflowEngine,
    test_session_factory: sessionmaker[Session],
) -> None:
    project_id = create_project(client, "表达问题退回项目")
    upload_cat_knowledge(
        client,
        "成年猫呕吐时应记录频率、饮水和精神状态，持续异常时联系兽医。",
    )
    started = start_workflow(client, project_id)

    with patch.object(
        workflow_engine.knowledge_service,
        "search",
        wraps=workflow_engine.knowledge_service.search,
    ) as search_mock:
        first_review = select_first_topic(client, project_id, started)
        first_draft_id = first_review["draft_version_id"]
        first_review_id = first_review["review_task_id"]
        first_chunk_ids = first_review["chunk_ids"]
        assert search_mock.call_count == 1

        response = client.post(
            f"/api/v1/reviews/{first_review_id}/reject",
            json={
                "rejection_type": "expression",
                "feedback": "表达过于复杂，请改得更易懂。",
            },
        )
        assert response.status_code == 200
        second_review = response.json()
        assert second_review["status"] == "waiting_review"
        assert second_review["revision_count"] == 1
        assert second_review["chunk_ids"] == first_chunk_ids
        assert second_review["draft_version_id"] != first_draft_id
        assert second_review["review_task_id"] != first_review_id
        assert search_mock.call_count == 1

    with test_session_factory() as db:
        assert db.scalar(select(func.count()).select_from(DraftVersion)) == 2
        old_review = db.get(ReviewTask, first_review_id)
        assert old_review is not None
        assert old_review.status == "rejected"
        assert old_review.rejection_type == "expression"


def test_fact_rejection_retrieves_again_and_creates_new_version(
    client: TestClient,
    workflow_engine: WorkflowEngine,
) -> None:
    project_id = create_project(client, "事实问题退回项目")
    upload_cat_knowledge(
        client,
        "成年猫呕吐时应记录频率和精神状态，症状持续时联系兽医。",
    )
    started = start_workflow(client, project_id)

    with patch.object(
        workflow_engine.knowledge_service,
        "search",
        wraps=workflow_engine.knowledge_service.search,
    ) as search_mock:
        first_review = select_first_topic(client, project_id, started)
        assert search_mock.call_count == 1

        response = client.post(
            f"/api/v1/reviews/{first_review['review_task_id']}/reject",
            json={
                "rejection_type": "fact",
                "feedback": "事实依据需要重新检索。",
            },
        )

        assert response.status_code == 200
        second_review = response.json()
        assert second_review["status"] == "waiting_review"
        assert second_review["revision_count"] == 1
        assert second_review["draft_version_id"] != first_review["draft_version_id"]
        assert search_mock.call_count == 2


def test_sqlite_checkpointer_resumes_same_thread_after_engine_recreation(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
    knowledge_service: KnowledgeService,
    tmp_path: Path,
) -> None:
    project_id = create_project(client, "SQLite 恢复项目")
    upload_cat_knowledge(
        client,
        "成年猫呕吐时应记录频率、饮水和精神状态，持续异常时联系兽医。",
    )
    checkpoint_path = tmp_path / "workflow-checkpoints.db"

    connection_one = sqlite3.connect(checkpoint_path, check_same_thread=False)
    provider_one = FakeAIProvider()
    engine_one = WorkflowEngine(
        test_session_factory,
        provider=provider_one,
        knowledge_service=knowledge_service,
        artifact_service=ArtifactService(
            provider_one,
            generated_dir=tmp_path / "generated",
            export_dir=tmp_path / "exports",
            template_dir=Path(__file__).parents[1] / "app" / "templates",
        ),
        checkpointer=SqliteSaver(connection_one),
        checkpoint_connection=connection_one,
    )
    started = engine_one.start(
        project_id,
        WorkflowStartRequest(
            species="cat",
            life_stage="adult",
            seed_terms=["呕吐"],
        ),
    )
    original_thread_id = started.thread_id
    assert engine_one.checkpoint_next(original_thread_id) == (
        "wait_for_topic_selection",
    )
    connection_one.close()

    connection_two = sqlite3.connect(checkpoint_path, check_same_thread=False)
    provider_two = FakeAIProvider()
    engine_two = WorkflowEngine(
        test_session_factory,
        provider=provider_two,
        knowledge_service=knowledge_service,
        artifact_service=ArtifactService(
            provider_two,
            generated_dir=tmp_path / "generated",
            export_dir=tmp_path / "exports",
            template_dir=Path(__file__).parents[1] / "app" / "templates",
        ),
        checkpointer=SqliteSaver(connection_two),
        checkpoint_connection=connection_two,
    )
    waiting_review = engine_two.select_topic(
        project_id,
        started.topic_candidates[0].id,
    )
    assert waiting_review.thread_id == original_thread_id
    assert waiting_review.status == "waiting_review"
    connection_two.close()

    connection_three = sqlite3.connect(checkpoint_path, check_same_thread=False)
    provider_three = FakeAIProvider()
    engine_three = WorkflowEngine(
        test_session_factory,
        provider=provider_three,
        knowledge_service=knowledge_service,
        artifact_service=ArtifactService(
            provider_three,
            generated_dir=tmp_path / "generated",
            export_dir=tmp_path / "exports",
            template_dir=Path(__file__).parents[1] / "app" / "templates",
        ),
        checkpointer=SqliteSaver(connection_three),
        checkpoint_connection=connection_three,
    )
    assert waiting_review.review_task_id is not None
    completed = engine_three.approve_review(waiting_review.review_task_id)
    assert completed.thread_id == original_thread_id
    assert completed.status == "completed"
    assert engine_three.checkpoint_next(original_thread_id) == ()
    connection_three.close()


def test_reject_request_requires_feedback(client: TestClient) -> None:
    project_id = create_project(client, "退回参数验证项目")
    upload_cat_knowledge(client, "成年猫呕吐时需要记录症状并联系兽医。")
    waiting_review = select_first_topic(
        client,
        project_id,
        start_workflow(client, project_id),
    )

    response = client.post(
        f"/api/v1/reviews/{waiting_review['review_task_id']}/reject",
        json={"rejection_type": RejectionType.EXPRESSION.value, "feedback": ""},
    )

    assert response.status_code == 422
