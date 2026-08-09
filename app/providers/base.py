from abc import ABC, abstractmethod
from collections.abc import Sequence

from app.schemas.ai import (
    CardPlan,
    EvidenceItem,
    StructuredDraft,
    TopicCandidate,
    TopicContext,
)


class AIProviderError(RuntimeError):
    """Base error raised by an AI provider."""


class InsufficientEvidenceError(AIProviderError):
    """Raised when a draft cannot be grounded in the supplied evidence."""


class AIProvider(ABC):
    @abstractmethod
    async def generate_topics(self, context: TopicContext) -> list[TopicCandidate]:
        raise NotImplementedError

    @abstractmethod
    async def generate_draft(
        self,
        topic: TopicCandidate,
        evidence: Sequence[EvidenceItem],
    ) -> StructuredDraft:
        raise NotImplementedError

    @abstractmethod
    async def generate_xhs_copy(self, draft: StructuredDraft) -> str:
        raise NotImplementedError

    @abstractmethod
    async def generate_card_plan(self, draft: StructuredDraft) -> CardPlan:
        raise NotImplementedError
