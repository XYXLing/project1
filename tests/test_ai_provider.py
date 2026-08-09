import asyncio

import pytest

from app.providers.base import AIProviderError, InsufficientEvidenceError
from app.providers.fake import FakeAIProvider, FakeProviderMode
from app.schemas.ai import EvidenceItem, TopicCandidate, TopicContext
from app.schemas.knowledge import LifeStage, Species


def make_topic(species: Species = Species.CAT) -> TopicCandidate:
    return TopicCandidate(
        id="topic-1",
        title="宠物呕吐观察要点",
        reason="测试主题",
        species=species,
        life_stage=LifeStage.ADULT,
    )


def make_evidence(species: Species = Species.CAT) -> EvidenceItem:
    return EvidenceItem(
        chunk_id="chunk-1",
        content="记录症状频率、饮水和精神状态，持续异常时联系兽医。",
        species=species,
        life_stage=LifeStage.ADULT,
        document_title="测试知识",
        source_name="测试来源",
        source_location="段落 1",
    )


def test_fake_provider_is_deterministic_and_schema_valid() -> None:
    provider = FakeAIProvider()
    context = TopicContext(
        species=Species.CAT,
        life_stage=LifeStage.ADULT,
        seed_terms=["呕吐", "腹泻"],
    )

    first_topics = asyncio.run(provider.generate_topics(context))
    second_topics = asyncio.run(provider.generate_topics(context))
    assert first_topics == second_topics

    evidence = [make_evidence()]
    first_draft = asyncio.run(provider.generate_draft(first_topics[0], evidence))
    second_draft = asyncio.run(provider.generate_draft(first_topics[0], evidence))
    assert first_draft == second_draft
    assert first_draft.claims[0].chunk_ids == ["chunk-1"]

    xhs_copy = asyncio.run(provider.generate_xhs_copy(first_draft))
    card_plan = asyncio.run(provider.generate_card_plan(first_draft))
    assert "仅供科普，不能替代兽医诊疗" in xhs_copy
    assert len(card_plan.cards) == 3
    assert card_plan.cards[0].is_cover is True


def test_fake_provider_rejects_insufficient_evidence() -> None:
    provider = FakeAIProvider(FakeProviderMode.INSUFFICIENT_EVIDENCE)

    with pytest.raises(InsufficientEvidenceError):
        asyncio.run(provider.generate_draft(make_topic(), [make_evidence()]))


def test_fake_provider_fail_once_then_succeeds() -> None:
    provider = FakeAIProvider(FakeProviderMode.FAIL_ONCE)

    with pytest.raises(AIProviderError, match="failed once"):
        asyncio.run(provider.generate_draft(make_topic(), [make_evidence()]))

    draft = asyncio.run(provider.generate_draft(make_topic(), [make_evidence()]))
    assert draft.claims[0].chunk_ids == ["chunk-1"]
