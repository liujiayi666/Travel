from dataclasses import dataclass
from typing import Literal

import httpx
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.core.config import Settings, settings
from app.llm_langchain.errors import LangChainInvalidRequestError

ProviderName = Literal["deepseek", "glm"]
type LangChainProvider = ProviderName


@dataclass(frozen=True, slots=True)
class StructuredOutputConfig:
    method: Literal["json_schema", "function_calling"]
    strict: bool | None


@dataclass(frozen=True, slots=True)
class ProviderConfig:
    provider: ProviderName
    model: str
    base_url: str
    api_key: SecretStr
    max_output_tokens: int


def _configured_api_key(value: SecretStr | None) -> SecretStr | None:
    if value is None:
        return None

    normalized = value.get_secret_value().strip()
    if not normalized:
        return None

    return SecretStr(normalized)


def structured_output_config(
    provider: LangChainProvider,
) -> StructuredOutputConfig:
    if provider == "glm":
        return StructuredOutputConfig(
            method="function_calling",
            strict=False,
        )

    return StructuredOutputConfig(
        method="json_schema",
        strict=None,
    )


@dataclass(slots=True)
class ChatRuntime:
    provider: LangChainProvider
    model: ChatOpenAI
    max_output_tokens: int
    http_async_client: httpx.AsyncClient

    async def aclose(self) -> None:
        await self.http_async_client.aclose()


def resolve_provider_config(
    config: Settings,
    provider: LangChainProvider | None = None,
) -> ProviderConfig | None:
    selected = provider if provider is not None else config.llm_provider

    match selected:
        case "deepseek":
            api_key = _configured_api_key(config.deepseek_api_key)
            if api_key is None:
                return None

            return ProviderConfig(
                provider="deepseek",
                model=config.deepseek_model,
                base_url=config.deepseek_base_url,
                api_key=api_key,
                max_output_tokens=config.deepseek_max_token,
            )

        case "glm":
            api_key = _configured_api_key(config.glm_api_key)
            if api_key is None:
                return None

            return ProviderConfig(
                provider="glm",
                model=config.glm_model,
                base_url=config.glm_base_url,
                api_key=api_key,
                max_output_tokens=config.glm_max_token,
            )

        case _:
            raise LangChainInvalidRequestError(
                "LangChain agent supports only deepseek and glm providers"
            )


async def create_chat_runtime(
    app_config: Settings | None = None,
    *,
    provider: LangChainProvider | None = None,
) -> ChatRuntime | None:
    config = app_config if app_config is not None else settings
    provider_config = resolve_provider_config(config, provider)
    if provider_config is None:
        return None

    http_async_client = httpx.AsyncClient(timeout=config.llm_timeout)

    try:
        model = ChatOpenAI(
            model=provider_config.model,
            api_key=provider_config.api_key,
            base_url=provider_config.base_url,
            timeout=config.llm_timeout,
            stream_chunk_timeout=config.llm_timeout,
            max_retries=0,
            use_responses_api=True,
            output_version="responses/v1",
            store=False,
            stream_usage=True,
            http_async_client=http_async_client,
            http_socket_options=(),
        )
    except Exception:
        await http_async_client.aclose()
        raise

    return ChatRuntime(
        provider=provider_config.provider,
        model=model,
        max_output_tokens=provider_config.max_output_tokens,
        http_async_client=http_async_client,
    )
