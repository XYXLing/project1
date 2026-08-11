import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.providers.base import AIProviderError, InsufficientEvidenceError
from app.providers.doubao import DoubaoAIProvider
from app.providers.factory import create_ai_provider
from app.providers.fake import FakeAIProvider
from app.schemas.ai import EvidenceItem, StructuredDraft, TopicCandidate, TopicContext


def response(output_text: str) -> SimpleNamespace:
    return SimpleNamespace(output_text=output_text)


def mock_client(*outputs: str) -> SimpleNamespace:
    return SimpleNamespace(
        responses=SimpleNamespace(
            create=AsyncMock(side_effect=[response(output) for output in outputs])
        )
    )


def make_provider(client: SimpleNamespace) -> DoubaoAIProvider:
    return DoubaoAIProvider(
        api_key="test-key",
        model="test-doubao-model",
        base_url="https://example.test/api/v3",
        client=client,
    )


def make_context() -> TopicContext:
    return TopicContext(
        species="cat",
        life_stage="adult",
        seed_terms=["呕吐"],
    )


def make_topic() -> TopicCandidate:
    return TopicCandidate(
        id="topic-1",
        title="成年猫呕吐观察指南",
        reason="帮助主人记录症状",
        species="cat",
        life_stage="adult",
    )


def make_evidence() -> EvidenceItem:
    return EvidenceItem(
        chunk_id="chunk-real-1",
        content="成年猫呕吐时应记录频率、饮水和精神状态。",
        species="cat",
        life_stage="adult",
        document_title="成年猫呕吐知识",
        source_name="测试来源",
        source_location="段落 1",
    )


def draft_payload() -> dict[str, object]:
    return {
        "title": "成年猫呕吐观察指南",
        "summary": "记录症状变化并识别需要联系兽医的信号。",
        "target_species": "cat",
        "life_stage": "adult",
        "problem_overview": "呕吐需要结合频率和精神状态观察。",
        "possible_causes": ["可能原因较多，需要兽医检查判断。"],
        "checklist": ["记录呕吐频率", "观察饮水和精神状态"],
        "seek_vet_signals": ["症状持续或加重时联系兽医"],
        "common_mistakes": ["仅凭网络内容自行诊断"],
        "conclusion": "保留记录有助于兽医评估。",
        "disclaimer": "仅供科普，不能替代兽医诊疗。",
        "risk_level": "low",
        "claims": [
            {
                "text": "应记录呕吐频率、饮水和精神状态。",
                "chunk_ids": ["chunk-real-1"],
            }
        ],
    }


def test_generate_topics_uses_mocked_responses_api() -> None:
    output = json.dumps(
        {
            "topics": [
                {"title": "成年猫呕吐观察指南", "reason": "记录症状变化"},
                {"title": "猫咪呕吐的就医信号", "reason": "识别紧急情况"},
                {"title": "猫咪呕吐记录清单", "reason": "帮助兽医评估"},
            ]
        },
        ensure_ascii=False,
    )
    client = mock_client(output)
    provider = make_provider(client)

    topics = asyncio.run(provider.generate_topics(make_context()))

    assert len(topics) == 3
    assert topics[0].species.value == "cat"
    assert topics[0].life_stage.value == "adult"
    assert topics[0].id
    call = client.responses.create.await_args.kwargs
    assert call["model"] == "test-doubao-model"
    prompt = call["input"][0]["content"][0]["text"]
    assert "呕吐" in prompt
    assert "只返回一个合法 JSON 对象" in prompt


def test_generate_draft_prompt_contains_real_rag_evidence() -> None:
    client = mock_client(json.dumps(draft_payload(), ensure_ascii=False))
    provider = make_provider(client)

    draft = asyncio.run(provider.generate_draft(make_topic(), [make_evidence()]))

    assert isinstance(draft, StructuredDraft)
    assert draft.claims[0].chunk_ids == ["chunk-real-1"]
    prompt = client.responses.create.await_args.kwargs["input"][0]["content"][0]["text"]
    assert "本地 RAG 检索证据" in prompt
    assert "chunk-real-1" in prompt
    assert "成年猫呕吐时应记录频率" in prompt
    assert "不得编造来源或知识片段 ID" in prompt


def test_channel_generation_uses_mocked_responses() -> None:
    draft = StructuredDraft.model_validate(draft_payload())
    card_payload = {
        "cards": [
            {"order": 1, "title": draft.title, "body": draft.summary, "is_cover": True},
            {"order": 2, "title": "观察要点", "body": "记录频率"},
            {
                "order": 3,
                "title": "就医提醒",
                "body": "症状持续时联系兽医。仅供科普，不能替代兽医诊疗。",
            },
        ]
    }
    client = mock_client(
        "观察症状并记录变化。\n\n仅供科普，不能替代兽医诊疗。",
        json.dumps(card_payload, ensure_ascii=False),
    )
    provider = make_provider(client)

    xhs_copy = asyncio.run(provider.generate_xhs_copy(draft))
    card_plan = asyncio.run(provider.generate_card_plan(draft))

    assert "仅供科普，不能替代兽医诊疗" in xhs_copy
    assert len(card_plan.cards) == 3
    assert client.responses.create.await_count == 2


def test_provider_rejects_missing_evidence_and_invalid_json() -> None:
    provider = make_provider(mock_client("not-json"))

    with pytest.raises(InsufficientEvidenceError):
        asyncio.run(provider.generate_draft(make_topic(), []))
    with pytest.raises(AIProviderError, match="invalid TopicProposalResponse JSON"):
        asyncio.run(provider.generate_topics(make_context()))


def test_provider_wraps_sdk_errors_without_leaking_key() -> None:
    client = SimpleNamespace(
        responses=SimpleNamespace(
            create=AsyncMock(side_effect=RuntimeError("upstream unavailable"))
        )
    )
    provider = make_provider(client)

    with pytest.raises(AIProviderError, match="upstream unavailable") as error:
        asyncio.run(provider.generate_topics(make_context()))
    assert "test-key" not in str(error.value)


def test_provider_factory_switches_between_fake_and_doubao() -> None:
    fake_config = SimpleNamespace(
        llm_provider="fake",
        doubao_api_key=None,
        doubao_model="unused",
        doubao_base_url="https://example.test",
    )
    doubao_config = SimpleNamespace(
        llm_provider="doubao",
        doubao_api_key="test-key",
        doubao_model="selected-model",
        doubao_base_url="https://example.test/api/v3",
    )
    client = mock_client()

    assert isinstance(create_ai_provider(fake_config), FakeAIProvider)
    provider = create_ai_provider(doubao_config, client=client)
    assert isinstance(provider, DoubaoAIProvider)
    assert provider.model == "selected-model"


def test_provider_factory_rejects_bad_configuration() -> None:
    missing_key = SimpleNamespace(
        llm_provider="doubao",
        doubao_api_key=None,
        doubao_model="model",
        doubao_base_url="https://example.test",
    )
    unknown = SimpleNamespace(
        llm_provider="other",
        doubao_api_key=None,
        doubao_model="model",
        doubao_base_url="https://example.test",
    )

    with pytest.raises(AIProviderError, match="DOUBAO_API_KEY"):
        create_ai_provider(missing_key)
    with pytest.raises(AIProviderError, match="Unsupported LLM_PROVIDER"):
        create_ai_provider(unknown)
