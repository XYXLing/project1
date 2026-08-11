import json
from collections.abc import Sequence
from typing import Any, TypeVar
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ValidationError

from app.prompts.channels import build_card_prompt, build_xhs_prompt
from app.prompts.common import append_json_schema
from app.prompts.draft import build_draft_prompt
from app.prompts.topics import build_topic_prompt
from app.providers.base import AIProvider, AIProviderError, InsufficientEvidenceError
from app.schemas.ai import (
    CardPlan,
    EvidenceItem,
    StructuredDraft,
    TopicCandidate,
    TopicContext,
)


class TopicProposal(BaseModel):
    title: str
    reason: str


class TopicProposalResponse(BaseModel):
    topics: list[TopicProposal]


ResponseModel = TypeVar("ResponseModel", bound=BaseModel)


class DoubaoAIProvider(AIProvider):
    """OpenAI-compatible Doubao provider grounded by local RAG evidence."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        client: Any | None = None,
    ) -> None:
        if not api_key:
            raise AIProviderError("DOUBAO_API_KEY is required for the doubao provider")
        self.model = model
        self.base_url = base_url
        if client is None:
            try:
                from openai import AsyncOpenAI
            except ImportError as exc:
                raise AIProviderError(
                    'Doubao provider requires: python -m pip install -e ".[llm]"'
                ) from exc
            client = AsyncOpenAI(
                api_key=api_key,
                base_url=base_url,
                timeout=60.0,
                max_retries=2,
            )
        self.client = client

    async def generate_topics(self, context: TopicContext) -> list[TopicCandidate]:
        prompt = append_json_schema(
            build_topic_prompt(context),
            TopicProposalResponse.model_json_schema(),
        )
        proposals = await self._request_model(prompt, TopicProposalResponse)
        relevant_topics = [
            proposal
            for proposal in proposals.topics
            if not context.seed_terms
            or any(
                term.casefold() in proposal.title.casefold()
                for term in context.seed_terms
                if term.strip()
            )
        ]
        # Prefer exact keyword matches, but keep a usable fallback when a
        # compatible endpoint ignores this editorial constraint. Evidence
        # grounding is enforced strictly at draft generation time.
        selected_topics = relevant_topics or proposals.topics
        return [
            TopicCandidate(
                id=str(
                    uuid5(
                        NAMESPACE_URL,
                        f"{context.species}:{context.life_stage}:"
                        f"{_topic_title(context, proposal.title)}",
                    )
                ),
                title=_topic_title(context, proposal.title),
                reason=proposal.reason,
                species=context.species,
                life_stage=context.life_stage,
            )
            for proposal in selected_topics[:3]
        ]

    async def generate_draft(
        self,
        topic: TopicCandidate,
        evidence: Sequence[EvidenceItem],
    ) -> StructuredDraft:
        if not evidence:
            raise InsufficientEvidenceError(
                "At least one local evidence chunk is required"
            )
        prompt = append_json_schema(
            build_draft_prompt(topic, evidence),
            StructuredDraft.model_json_schema(),
        )
        return await self._request_model(prompt, StructuredDraft)

    async def generate_xhs_copy(self, draft: StructuredDraft) -> str:
        output = await self._request_text(build_xhs_prompt(draft))
        if "仅供科普，不能替代兽医诊疗" not in output:
            raise AIProviderError("Doubao Xiaohongshu copy is missing the disclaimer")
        return output

    async def generate_card_plan(self, draft: StructuredDraft) -> CardPlan:
        prompt = append_json_schema(
            build_card_prompt(draft),
            CardPlan.model_json_schema(),
        )
        card_plan = await self._request_model(prompt, CardPlan)
        if len(card_plan.cards) != 3:
            raise AIProviderError("Doubao card plan must contain exactly three cards")
        return card_plan

    async def _request_model(
        self,
        prompt: str,
        model_type: type[ResponseModel],
    ) -> ResponseModel:
        output = await self._request_text(prompt)
        try:
            return model_type.model_validate_json(_extract_json(output))
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            raise AIProviderError(
                f"Doubao returned invalid {model_type.__name__} JSON"
            ) from exc

    async def _request_text(self, prompt: str) -> str:
        try:
            response = await self.client.responses.create(
                model=self.model,
                input=[
                    {
                        "role": "user",
                        "content": [{"type": "input_text", "text": prompt}],
                    }
                ],
            )
        except Exception as exc:
            raise AIProviderError(f"Doubao API request failed: {exc}") from exc
        output = getattr(response, "output_text", "")
        if not isinstance(output, str) or not output.strip():
            raise AIProviderError("Doubao API returned no output_text")
        return output.strip()


def _extract_json(value: str) -> str:
    stripped = value.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()

    object_start = stripped.find("{")
    array_start = stripped.find("[")
    starts = [index for index in (object_start, array_start) if index >= 0]
    if not starts:
        raise ValueError("No JSON object found")
    start = min(starts)
    closing = "}" if stripped[start] == "{" else "]"
    end = stripped.rfind(closing)
    if end < start:
        raise ValueError("Incomplete JSON object")
    return stripped[start : end + 1]


def _topic_title(context: TopicContext, title: str) -> str:
    """Keep LLM topic ideas searchable by the user's seed terms."""
    if not context.seed_terms:
        return title
    if any(term.casefold() in title.casefold() for term in context.seed_terms):
        return title
    return f"{context.seed_terms[0]}：{title}"
