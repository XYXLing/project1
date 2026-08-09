from collections.abc import Sequence
from enum import StrEnum
from uuid import NAMESPACE_URL, uuid5

from app.providers.base import AIProvider, AIProviderError, InsufficientEvidenceError
from app.schemas.ai import (
    CardItem,
    CardPlan,
    Claim,
    EvidenceItem,
    RiskLevel,
    StructuredDraft,
    TopicCandidate,
    TopicContext,
)


class FakeProviderMode(StrEnum):
    SUCCESS = "success"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    FAIL_ONCE = "fail_once"


class FakeAIProvider(AIProvider):
    """Deterministic, offline AI provider for development and tests."""

    def __init__(self, mode: FakeProviderMode = FakeProviderMode.SUCCESS) -> None:
        self.mode = mode
        self._has_failed = False

    def _before_generation(self) -> None:
        if self.mode == FakeProviderMode.FAIL_ONCE and not self._has_failed:
            self._has_failed = True
            raise AIProviderError("Fake provider failed once")

    async def generate_topics(self, context: TopicContext) -> list[TopicCandidate]:
        self._before_generation()
        terms = context.seed_terms[:3] or ["常见健康问题", "日常观察", "就医信号"]
        return [
            TopicCandidate(
                id=str(
                    uuid5(
                        NAMESPACE_URL,
                        f"{context.species}:{context.life_stage}:{term}",
                    )
                ),
                title=f"{term}：观察要点与就医提醒",
                reason="基于本地知识证据整理常见问题和就医信号",
                species=context.species,
                life_stage=context.life_stage,
            )
            for term in terms
        ]

    async def generate_draft(
        self,
        topic: TopicCandidate,
        evidence: Sequence[EvidenceItem],
    ) -> StructuredDraft:
        self._before_generation()
        if self.mode == FakeProviderMode.INSUFFICIENT_EVIDENCE or not evidence:
            raise InsufficientEvidenceError("Insufficient evidence to generate a draft")

        selected_evidence = list(evidence[:2])
        claims = [
            Claim(
                text=item.content[:120].strip(),
                chunk_ids=[item.chunk_id],
            )
            for item in selected_evidence
        ]
        evidence_summaries = [item.content[:80].strip() for item in selected_evidence]

        return StructuredDraft(
            title=topic.title,
            summary="根据本地知识库证据整理宠物症状观察与就医提示。",
            target_species=topic.species,
            life_stage=topic.life_stage,
            problem_overview=evidence_summaries[0],
            possible_causes=["症状可能有多种原因，需要结合兽医检查判断。"],
            checklist=["记录症状时间和频率", "观察饮食、饮水和精神状态"],
            seek_vet_signals=["症状持续或快速加重时及时联系兽医"],
            common_mistakes=["仅凭网络内容自行诊断", "未经兽医指导自行用药"],
            conclusion="保留观察记录和来源信息，有助于后续兽医评估。",
            disclaimer="仅供科普，不能替代兽医诊疗。",
            risk_level=RiskLevel.LOW,
            claims=claims,
        )

    async def generate_xhs_copy(self, draft: StructuredDraft) -> str:
        self._before_generation()
        return "\n\n".join(
            [
                draft.title,
                draft.summary,
                "观察清单：" + "；".join(draft.checklist),
                draft.disclaimer,
            ]
        )

    async def generate_card_plan(self, draft: StructuredDraft) -> CardPlan:
        self._before_generation()
        return CardPlan(
            cards=[
                CardItem(order=1, title=draft.title, body=draft.summary, is_cover=True),
                CardItem(
                    order=2,
                    title="观察要点",
                    body="；".join(draft.checklist),
                ),
                CardItem(
                    order=3,
                    title="就医提醒",
                    body="；".join(draft.seek_vet_signals),
                ),
            ]
        )
