import asyncio

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.content import Citation, DraftVersion
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.models.project import ContentProject
from app.providers.base import InsufficientEvidenceError
from app.providers.fake import FakeAIProvider, FakeProviderMode
from app.services.content_service import ContentService
from tests.test_ai_provider import make_topic


def create_project_and_chunk(db: Session) -> tuple[ContentProject, KnowledgeChunk]:
    project = ContentProject(title="猫咪呕吐科普内容")
    document = KnowledgeDocument(
        title="成年猫呕吐知识",
        file_path="data/knowledge/test.md",
        species="cat",
        life_stage="adult",
        source_name="测试来源",
    )
    chunk = KnowledgeChunk(
        content="记录猫呕吐频率和精神状态，症状持续时联系兽医。",
        chunk_index=0,
        source_location="段落 1",
    )
    document.chunks = [chunk]
    db.add_all([project, document])
    db.commit()
    db.refresh(project)
    db.refresh(chunk)
    return project, chunk


def test_generation_creates_draft_and_citation(
    test_session_factory: sessionmaker[Session],
) -> None:
    with test_session_factory() as db:
        project, chunk = create_project_and_chunk(db)
        service = ContentService(FakeAIProvider())

        version = asyncio.run(
            service.generate_draft_version(
                db,
                project_id=project.id,
                topic=make_topic(),
                chunk_ids=[chunk.id],
            )
        )

        assert version.version_number == 1
        assert version.risk_level == "low"
        draft = service.parse_draft(version)
        assert draft.claims[0].chunk_ids == [chunk.id]

        citation = db.scalar(
            select(Citation).where(Citation.draft_version_id == version.id)
        )
        assert citation is not None
        assert citation.chunk_id == chunk.id
        assert citation.claim_text == draft.claims[0].text


def test_regeneration_creates_new_version_without_overwriting(
    test_session_factory: sessionmaker[Session],
) -> None:
    with test_session_factory() as db:
        project, chunk = create_project_and_chunk(db)
        service = ContentService(FakeAIProvider())

        first = asyncio.run(
            service.generate_draft_version(
                db,
                project_id=project.id,
                topic=make_topic(),
                chunk_ids=[chunk.id],
            )
        )
        original_content = first.content_json
        second = asyncio.run(
            service.generate_draft_version(
                db,
                project_id=project.id,
                topic=make_topic(),
                chunk_ids=[chunk.id],
            )
        )

        assert first.id != second.id
        assert (first.version_number, second.version_number) == (1, 2)
        stored_first = db.get(DraftVersion, first.id)
        assert stored_first is not None
        assert stored_first.content_json == original_content
        assert db.scalar(select(func.count()).select_from(DraftVersion)) == 2
        assert db.scalar(select(func.count()).select_from(Citation)) == 2


def test_insufficient_evidence_does_not_create_version(
    test_session_factory: sessionmaker[Session],
) -> None:
    with test_session_factory() as db:
        project, chunk = create_project_and_chunk(db)
        service = ContentService(FakeAIProvider(FakeProviderMode.INSUFFICIENT_EVIDENCE))

        with pytest.raises(InsufficientEvidenceError):
            asyncio.run(
                service.generate_draft_version(
                    db,
                    project_id=project.id,
                    topic=make_topic(),
                    chunk_ids=[chunk.id],
                )
            )

        assert db.scalar(select(func.count()).select_from(DraftVersion)) == 0
        assert db.scalar(select(func.count()).select_from(Citation)) == 0
