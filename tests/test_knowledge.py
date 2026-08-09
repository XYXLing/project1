from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.services.knowledge_service import KnowledgeService


def upload_document(
    client: TestClient,
    *,
    filename: str,
    content: str,
    title: str = "宠物知识",
    species: str = "cat",
    life_stage: str = "adult",
) -> dict[str, object]:
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": (filename, content.encode("utf-8"), "text/plain")},
        data={
            "title": title,
            "species": species,
            "life_stage": life_stage,
            "source_name": "测试知识来源",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_upload_markdown_and_list_documents(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
) -> None:
    content = (
        "猫咪偶尔呕吐可能与进食过快有关，需要观察精神状态和饮水情况。"
        "如果持续呕吐，应及时咨询兽医。\n\n"
        "短段。\n\n出现呼吸困难或明显虚弱时，需要尽快就医。"
    )
    created = upload_document(client, filename="cat-guide.md", content=content)

    assert created["species"] == "cat"
    assert created["life_stage"] == "adult"
    assert created["is_active"] is True
    assert Path(str(created["file_path"])).is_file()

    list_response = client.get("/api/v1/knowledge/documents")
    assert list_response.status_code == 200
    assert list_response.json() == [created]

    with test_session_factory() as db:
        chunk_count = db.scalar(select(func.count()).select_from(KnowledgeChunk))
    assert chunk_count == 2


def test_upload_txt_document(client: TestClient) -> None:
    created = upload_document(
        client,
        filename="dog-guide.txt",
        content="成年犬每天都需要适量活动和稳定饮水，并根据身体情况调整运动强度。",
        species="dog",
    )

    assert created["title"] == "宠物知识"
    assert Path(str(created["file_path"])).suffix == ".txt"


def test_rejects_unsupported_file_type(client: TestClient) -> None:
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("guide.pdf", b"not a pdf", "application/pdf")},
        data={
            "title": "无效知识",
            "species": "cat",
            "life_stage": "adult",
            "source_name": "测试来源",
        },
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Only .md and .txt files are supported"}


def test_search_filters_species_life_stage_and_inactive_documents(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
    knowledge_service: KnowledgeService,
) -> None:
    cat_adult = upload_document(
        client,
        filename="cat-adult.md",
        content="成年猫反复呕吐时，需要记录呕吐频率并观察精神状态，必要时联系兽医。",
        title="成年猫知识",
    )
    upload_document(
        client,
        filename="dog-adult.md",
        content="成年犬反复呕吐时，需要记录症状并咨询兽医。",
        title="成年犬知识",
        species="dog",
    )
    upload_document(
        client,
        filename="cat-senior.md",
        content="老年猫反复呕吐时，需要记录症状并咨询兽医。",
        title="老年猫知识",
        life_stage="senior",
    )

    with test_session_factory() as db:
        results = knowledge_service.search(
            db,
            query="呕吐",
            species="cat",
            life_stage="adult",
        )
        assert len(results) == 1
        assert results[0].document_title == "成年猫知识"
        assert results[0].score > 0

        document = db.get(KnowledgeDocument, cat_adult["id"])
        assert document is not None
        document.is_active = False
        db.commit()

        inactive_results = knowledge_service.search(
            db,
            query="呕吐",
            species="cat",
            life_stage="adult",
        )
        assert inactive_results == []


def test_search_returns_empty_list_without_match(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
    knowledge_service: KnowledgeService,
) -> None:
    upload_document(
        client,
        filename="feeding.md",
        content="成年猫应保持稳定饮水，并根据体重选择合适食物。",
    )

    with test_session_factory() as db:
        results = knowledge_service.search(
            db,
            query="关节康复训练",
            species="cat",
            life_stage="adult",
        )

    assert results == []
