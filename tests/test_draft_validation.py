import asyncio

import pytest

from app.providers.fake import FakeAIProvider
from app.schemas.ai import Claim, RiskLevel, StructuredDraft
from app.schemas.knowledge import Species
from app.services.draft_validation import DraftValidationError, validate_draft
from tests.test_ai_provider import make_evidence, make_topic


def make_draft() -> StructuredDraft:
    return asyncio.run(FakeAIProvider().generate_draft(make_topic(), [make_evidence()]))


def test_high_risk_terms_change_risk_level() -> None:
    draft = make_draft().model_copy(
        update={"seek_vet_signals": ["出现呼吸困难时应立即就医"]}
    )

    validated = validate_draft(draft, {"chunk-1": make_evidence()})

    assert validated.risk_level == RiskLevel.HIGH


@pytest.mark.parametrize("phrase", ["确定患有", "保证治愈"])
def test_prohibited_medical_claims_are_rejected(phrase: str) -> None:
    draft = make_draft().model_copy(update={"conclusion": phrase})

    with pytest.raises(DraftValidationError, match="prohibited phrase"):
        validate_draft(draft, {"chunk-1": make_evidence()})


def test_claim_without_chunk_reference_is_rejected() -> None:
    draft = make_draft().model_copy(
        update={"claims": [Claim(text="没有引用的事实", chunk_ids=[])]}
    )

    with pytest.raises(DraftValidationError, match="cite at least one chunk"):
        validate_draft(draft, {"chunk-1": make_evidence()})


def test_unknown_chunk_reference_is_rejected() -> None:
    draft = make_draft().model_copy(
        update={"claims": [Claim(text="错误引用", chunk_ids=["missing"])]}
    )

    with pytest.raises(DraftValidationError, match="unknown chunk"):
        validate_draft(draft, {"chunk-1": make_evidence()})


def test_species_mismatch_is_rejected() -> None:
    dog_evidence = make_evidence(Species.DOG)

    with pytest.raises(DraftValidationError, match="species"):
        validate_draft(make_draft(), {"chunk-1": dog_evidence})


def test_missing_disclaimer_is_rejected() -> None:
    draft = make_draft().model_copy(update={"disclaimer": "普通提示"})

    with pytest.raises(DraftValidationError, match="disclaimer"):
        validate_draft(draft, {"chunk-1": make_evidence()})
