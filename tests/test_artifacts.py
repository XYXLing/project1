import asyncio
import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.content import Artifact, Citation, DraftVersion
from app.models.knowledge import KnowledgeChunk
from app.services.artifact_service import ArtifactServiceError
from app.workflows.graph import WorkflowEngine
from tests.test_workflow_api import (
    create_project,
    select_first_topic,
    start_workflow,
    upload_cat_knowledge,
)

EXPECTED_EXPORT_FILES = {
    "xiaohongshu.txt",
    "wechat.html",
    "card-plan.json",
    "citations.json",
    "manifest.json",
}


def prepare_waiting_review(client: TestClient, project_id: str) -> dict[str, object]:
    started = start_workflow(client, project_id)
    return select_first_topic(client, project_id, started)


def test_unapproved_draft_cannot_generate_artifacts(
    client: TestClient,
    workflow_engine: WorkflowEngine,
    test_session_factory: sessionmaker[Session],
) -> None:
    project_id = create_project(client, "未审核草稿")
    upload_cat_knowledge(client, "成年猫呕吐时应记录频率并及时联系兽医。")
    waiting_review = prepare_waiting_review(client, project_id)

    with test_session_factory() as db:
        with pytest.raises(ArtifactServiceError, match="Only approved"):
            asyncio.run(
                workflow_engine.artifact_service.generate_for_draft(
                    db,
                    project_id=project_id,
                    draft_version_id=str(waiting_review["draft_version_id"]),
                )
            )

    response = client.post(f"/api/v1/projects/{project_id}/export")
    assert response.status_code == 409


def test_approval_generates_artifacts_and_export_package(
    client: TestClient,
    workflow_engine: WorkflowEngine,
    test_session_factory: sessionmaker[Session],
) -> None:
    project_id = create_project(client, "第六阶段产物")
    upload_cat_knowledge(
        client,
        "<script>alert('x')</script> 成年猫呕吐时应记录频率、饮水和精神状态，"
        "症状持续时联系兽医。",
    )
    waiting_review = prepare_waiting_review(client, project_id)
    draft_version_id = str(waiting_review["draft_version_id"])

    approved = client.post(
        f"/api/v1/reviews/{waiting_review['review_task_id']}/approve"
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"

    artifacts_response = client.get(f"/api/v1/projects/{project_id}/artifacts")
    assert artifacts_response.status_code == 200
    artifacts = artifacts_response.json()
    assert {item["artifact_type"] for item in artifacts} == {
        "xiaohongshu",
        "wechat",
        "card_plan",
    }
    assert {item["draft_version_id"] for item in artifacts} == {draft_version_id}

    preview_responses = {
        item["artifact_type"]: client.get(
            f"/api/v1/projects/{project_id}/artifacts/{item['id']}/content"
        )
        for item in artifacts
    }
    assert preview_responses["xiaohongshu"].status_code == 200
    assert "仅供科普" in preview_responses["xiaohongshu"].text
    assert preview_responses["wechat"].status_code == 200
    assert "引用来源" in preview_responses["wechat"].text
    assert preview_responses["card_plan"].status_code == 200
    assert len(preview_responses["card_plan"].json()["cards"]) == 3

    paths = {item["artifact_type"]: Path(item["file_path"]) for item in artifacts}
    xhs_text = paths["xiaohongshu"].read_text(encoding="utf-8")
    assert "呕吐" in xhs_text
    assert "#猫咪健康" in xhs_text
    assert "仅供科普，不能替代兽医诊疗。" in xhs_text

    card_plan = json.loads(paths["card_plan"].read_text(encoding="utf-8"))
    assert len(card_plan["cards"]) == 3

    wechat_html = paths["wechat"].read_text(encoding="utf-8")
    assert "引用来源" in wechat_html
    assert "&lt;script&gt;" in wechat_html
    assert "<script>" not in wechat_html

    drafts_response = client.get(f"/api/v1/projects/{project_id}/drafts")
    assert drafts_response.status_code == 200
    drafts = drafts_response.json()
    assert len(drafts) == 1
    assert drafts[0]["status"] == "approved"
    assert drafts[0]["citations"]

    export_response = client.post(f"/api/v1/projects/{project_id}/export")
    assert export_response.status_code == 200
    assert export_response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(export_response.content)) as archive:
        assert set(archive.namelist()) == EXPECTED_EXPORT_FILES
        manifest = json.loads(archive.read("manifest.json"))
        assert set(manifest["files"]) == EXPECTED_EXPORT_FILES
        assert manifest["project_id"] == project_id
        assert manifest["draft_version_id"] == draft_version_id

        citations = json.loads(archive.read("citations.json"))
        assert citations
        assert citations[0]["chunk_id"]

    with test_session_factory() as db:
        artifact_rows = list(
            db.scalars(select(Artifact).where(Artifact.project_id == project_id))
        )
        assert len(artifact_rows) == 4
        citation = db.scalar(
            select(Citation).where(Citation.draft_version_id == draft_version_id)
        )
        assert citation is not None
        assert db.get(KnowledgeChunk, citation.chunk_id) is not None
        draft = db.get(DraftVersion, draft_version_id)
        assert draft is not None and draft.status == "approved"

    # Generation is idempotent: a second call does not add duplicate channel rows.
    with test_session_factory() as db:
        asyncio.run(
            workflow_engine.artifact_service.generate_for_draft(
                db,
                project_id=project_id,
                draft_version_id=draft_version_id,
            )
        )
        assert (
            len(
                list(
                    db.scalars(
                        select(Artifact).where(Artifact.project_id == project_id)
                    )
                )
            )
            == 4
        )


def test_artifact_endpoints_return_404_for_missing_project(
    client: TestClient,
) -> None:
    assert client.get("/api/v1/projects/missing/drafts").status_code == 404
    assert client.get("/api/v1/projects/missing/artifacts").status_code == 404
    assert client.post("/api/v1/projects/missing/export").status_code == 404


def test_artifact_content_rejects_missing_artifact(
    client: TestClient,
) -> None:
    project_id = create_project(client, "缺失产物测试")

    response = client.get(f"/api/v1/projects/{project_id}/artifacts/missing/content")

    assert response.status_code == 404
