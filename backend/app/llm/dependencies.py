from dataclasses import dataclass

from fastapi import Request
from openai import AsyncOpenAI

from app.llm.contracts import LlmProvider
from app.llm.errors import LlmNotConfiguredError
from app.llm.openai_compatible_provider import OpenAICompatibleProvider
from app.llm.openai_responses_provider import OpenAIResponsesProvider
from app.llm.runtime_config import (
    ResolvedLlmConfig,
    RuntimeService,
    log_resolved_llm_config,
    resolve_llm_config,
)


@dataclass
class LlmRuntime:
    provider: LlmProvider
    client: AsyncOpenAI


def create_llm_runtime(
    config: ResolvedLlmConfig | None = None,
    *,
    service: RuntimeService = "api",
    log_config: bool = True,
) -> LlmRuntime | None:
    resolved = config if config is not None else resolve_llm_config()
    if log_config:
        log_resolved_llm_config(resolved, service=service)
    if resolved is None:
        return None
    client = AsyncOpenAI(
        api_key=resolved.api_key.get_secret_value(),
        base_url=resolved.base_url,
        timeout=resolved.timeout,
        max_retries=resolved.max_retries,
    )
    provider: LlmProvider
    if resolved.transport == "responses":
        provider = OpenAIResponsesProvider(
            client,
            resolved.model,
            max_tokens=resolved.max_output_tokens,
        )
    else:
        provider = OpenAICompatibleProvider(
            client,
            resolved.model,
            max_tokens=resolved.max_output_tokens,
            reconcile_output_tokens_with_total=(resolved.reconcile_output_tokens_with_total),
        )
    return LlmRuntime(provider=provider, client=client)


def get_llm_provider(request: Request) -> LlmProvider:
    provider = request.app.state.llm_provider
    if provider is None:
        raise LlmNotConfiguredError()
    return provider
