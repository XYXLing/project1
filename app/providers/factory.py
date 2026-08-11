from typing import Any, Protocol

from app.core.config import settings
from app.providers.base import AIProvider, AIProviderError
from app.providers.doubao import DoubaoAIProvider
from app.providers.fake import FakeAIProvider


class ProviderSettings(Protocol):
    llm_provider: str
    doubao_api_key: str | None
    doubao_model: str
    doubao_base_url: str


def create_ai_provider(
    config: ProviderSettings = settings,
    *,
    client: Any | None = None,
) -> AIProvider:
    provider_name = config.llm_provider.strip().casefold()
    if provider_name == "fake":
        return FakeAIProvider()
    if provider_name == "doubao":
        if not config.doubao_api_key:
            raise AIProviderError(
                "LLM_PROVIDER=doubao requires the DOUBAO_API_KEY environment variable"
            )
        return DoubaoAIProvider(
            api_key=config.doubao_api_key,
            model=config.doubao_model,
            base_url=config.doubao_base_url,
            client=client,
        )
    raise AIProviderError(f"Unsupported LLM_PROVIDER: {config.llm_provider}")
