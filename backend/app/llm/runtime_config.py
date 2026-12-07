import logging
import sys
from dataclasses import dataclass
from typing import Literal

from pydantic import SecretStr

from app.core.config import ConfigurationSource, Settings, settings

ProviderName = Literal["deepseek", "glm", "gemini", "openai"]
LlmTransport = Literal["chat_completions", "responses"]
RuntimeService = Literal["api", "studio"]

logger = logging.getLogger("travel.runtime_config")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s:%(name)s:%(message)s"))
    logger.addHandler(handler)


@dataclass(frozen=True, slots=True)
class ResolvedLlmConfig:
    provider: ProviderName
    transport: LlmTransport
    model: str
    base_url: str
    api_key: SecretStr
    max_output_tokens: int
    timeout: float
    max_retries: int
    source: ConfigurationSource
    dotenv_path: str | None
    reconcile_output_tokens_with_total: bool = False

    def describe(self) -> str:
        dotenv_path = self.dotenv_path or "none"
        return (
            f"provider={self.provider} "
            f"transport={self.transport} "
            f"model={self.model} "
            f"max_output_tokens={self.max_output_tokens} "
            f"source={self.source} "
            f"dotenv_path={dotenv_path} "
            "api_key_configured=true"
        )

    def log_fields(self) -> dict[str, str | int | bool]:
        return {
            "provider": self.provider,
            "transport": self.transport,
            "model": self.model,
            "max_output_tokens": self.max_output_tokens,
            "source": self.source,
            "dotenv_path": self.dotenv_path or "",
            "api_key_configured": True,
        }


def _configured_api_key(value: SecretStr | None) -> SecretStr | None:
    if value is None:
        return None
    api_key = value.get_secret_value().strip()
    return SecretStr(api_key) if api_key else None


def log_resolved_llm_config(
    config: ResolvedLlmConfig | None,
    *,
    service: RuntimeService,
) -> None:
    if config is None:
        logger.warning(
            "ResolvedLlmConfig: service=%s provider=%s source=%s "
            "dotenv_path=%s api_key_configured=false",
            service,
            settings.llm_provider,
            settings.configuration_source,
            settings.dotenv_path or "none",
            extra={
                "service": service,
                "provider": settings.llm_provider,
                "source": settings.configuration_source,
                "dotenv_path": str(settings.dotenv_path) if settings.dotenv_path else "",
                "api_key_configured": False,
            },
        )
        return

    logger.info(
        "ResolvedLlmConfig: service=%s %s",
        service,
        config.describe(),
        extra={
            "service": service,
            **config.log_fields(),
        },
    )


def resolve_llm_config(config: Settings = settings) -> ResolvedLlmConfig | None:
    match config.llm_provider:
        case "deepseek":
            api_key = _configured_api_key(config.deepseek_api_key)
            if api_key is None:
                return None
            return ResolvedLlmConfig(
                provider="deepseek",
                transport="responses",
                model=config.deepseek_model,
                base_url=config.deepseek_base_url,
                api_key=api_key,
                max_output_tokens=config.deepseek_max_token,
                timeout=config.llm_timeout,
                max_retries=config.llm_max_retries,
                source=config.configuration_source,
                dotenv_path=str(config.dotenv_path) if config.dotenv_path is not None else None,
            )
        case "glm":
            api_key = _configured_api_key(config.glm_api_key)
            if api_key is None:
                return None
            return ResolvedLlmConfig(
                provider="glm",
                transport="responses",
                model=config.glm_model,
                base_url=config.glm_base_url,
                api_key=api_key,
                max_output_tokens=config.glm_max_token,
                timeout=config.llm_timeout,
                max_retries=config.llm_max_retries,
                source=config.configuration_source,
                dotenv_path=str(config.dotenv_path) if config.dotenv_path is not None else None,
            )
        case "gemini":
            api_key = _configured_api_key(config.gemini_api_key)
            if api_key is None:
                return None
            return ResolvedLlmConfig(
                provider="gemini",
                transport="chat_completions",
                model=config.gemini_model,
                base_url=config.gemini_base_url,
                api_key=api_key,
                max_output_tokens=config.gemini_max_token,
                timeout=config.llm_timeout,
                max_retries=config.llm_max_retries,
                source=config.configuration_source,
                dotenv_path=str(config.dotenv_path) if config.dotenv_path is not None else None,
                reconcile_output_tokens_with_total=True,
            )
        case "openai":
            api_key = _configured_api_key(config.openai_api_key)
            if api_key is None:
                return None
            return ResolvedLlmConfig(
                provider="openai",
                transport="responses",
                model=config.openai_model,
                base_url=config.openai_base_url,
                api_key=api_key,
                max_output_tokens=config.openai_max_token,
                timeout=config.llm_timeout,
                max_retries=config.llm_max_retries,
                source=config.configuration_source,
                dotenv_path=str(config.dotenv_path) if config.dotenv_path is not None else None,
            )
        case _:
            return None
