from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.knowledge import get_knowledge_service
from app.core.database import Base, get_db
from app.main import app
from app.providers.fake import FakeAIProvider
from app.services.artifact_service import ArtifactService
from app.services.knowledge_service import KnowledgeService
from app.workflows.graph import WorkflowEngine, get_workflow_engine


@pytest.fixture
def test_session_factory() -> Generator[sessionmaker[Session], None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=test_engine)
    yield session_factory
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture
def knowledge_service(tmp_path: Path) -> KnowledgeService:
    return KnowledgeService(tmp_path / "knowledge")


@pytest.fixture
def workflow_engine(
    test_session_factory: sessionmaker[Session],
    knowledge_service: KnowledgeService,
    tmp_path: Path,
) -> WorkflowEngine:
    provider = FakeAIProvider()
    return WorkflowEngine(
        test_session_factory,
        provider=provider,
        knowledge_service=knowledge_service,
        artifact_service=ArtifactService(
            provider,
            generated_dir=tmp_path / "generated",
            export_dir=tmp_path / "exports",
            template_dir=Path(__file__).parents[1] / "app" / "templates",
        ),
        checkpointer=InMemorySaver(),
    )


@pytest.fixture
def client(
    test_session_factory: sessionmaker[Session],
    knowledge_service: KnowledgeService,
    workflow_engine: WorkflowEngine,
) -> Generator[TestClient, None, None]:

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_knowledge_service] = lambda: knowledge_service
    app.dependency_overrides[get_workflow_engine] = lambda: workflow_engine
    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
