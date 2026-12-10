import os
from decimal import Decimal
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ENV_FILE = BACKEND_ROOT / ".env"
ConfigurationSource = Literal["dotenv", "environment"]


def _selected_configuration_source() -> ConfigurationSource:
    configured_source = os.getenv("CONFIG_SOURCE", "").strip().lower()
    if configured_source:
        if configured_source == "dotenv":
            return "dotenv"
        if configured_source == "environment":
            return "environment"
        raise ValueError("CONFIG_SOURCE must be 'dotenv' or 'environment'")

    app_env = os.getenv("APP_ENV", "development").strip().lower()
    if app_env in {"test", "production"}:
        return "environment"
    return "dotenv"


class Settings(BaseSettings):
    app_env: Literal["development", "test", "production"] = "development"
    model_config = SettingsConfigDict(
        env_file=BACKEND_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
    )

    app_name: str = "Travel Copilot"
    database_url: str = "postgresql+psycopg_async://travel:travel@localhost:5432/travel"
    session_ttl_days: int = 7
    auth_cookie_name: str = "session"
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    frontend_origin: str = "http://localhost:5173"

    llm_provider: Literal["deepseek", "glm", "gemini", "openai"] = "deepseek"
    llm_fallback_provider: Literal["deepseek", "glm", "gemini", "openai"] | None = None
    llm_timeout: float = Field(default=30.0, gt=0)
    llm_max_retries: int = Field(default=0, ge=0, le=5)
    chat_context_max_messages: int = Field(default=40, gt=0)
    chat_context_max_chars: int = Field(default=16_000, gt=0)
    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    deepseek_max_token: int = 8192

    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-6-astra"
    openai_max_token: int = 8192

    glm_api_key: SecretStr | None = None
    glm_model: str = "glm-5.3-flash"
    glm_base_url: str = "https://open.bigmodel.cn/api/v1"
    glm_max_token: int = 8192

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_max_token: int = 8192

    conversation_lease_seconds: int = Field(default=90, gt=0)

    app_timezone: str = "Asia/Shanghai"

    # 单次 HTTP request: 3s
    # 整个 Tool:        25s
    # 整个 AgentRun:    60s
    # Conversation lease: 90s
    tool_timeout: float = Field(default=25.0, gt=0)
    tool_request_timeout: float = Field(default=3.0, gt=0)
    tool_max_attempts: int = Field(default=3, ge=1, le=5)
    tool_retry_base_delay: float = Field(default=0.2, gt=0, le=5)

    mcp_timeout: float = Field(default=10.0, gt=0)
    mcp_max_tool_pages: int = Field(default=10, ge=1, le=50)
    mcp_max_tools: int = Field(default=20, ge=1, le=100)
    mcp_max_remote_servers: int = Field(default=4, ge=1, le=8)
    mcp_max_total_tools: int = Field(default=20, ge=1, le=100)

    agent_run_timeout: float = Field(default=60.0, gt=0)
    agent_max_steps: int = Field(default=5, ge=1, le=10)

    agent_max_total_tokens: int = Field(default=30_000, gt=0)

    llm_input_cost_per_million_usd: Decimal | None = Field(default=None, ge=0)
    llm_output_cost_per_million_usd: Decimal | None = Field(default=None, ge=0)
    agent_max_tool_calls_per_step: int = Field(default=4, ge=1, le=8)

    langsmith_tracing: bool = False
    langsmith_endpoint: str = "https://apac.api.smith.langchain.com"
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = Field(default="travel-assistant", min_length=1)
    langsmith_workspace_id: str | None = None

    @property
    def has_langsmith_api_key(self) -> bool:
        if self.langsmith_api_key is None:
            return False
        value = self.langsmith_api_key.get_secret_value().strip()
        return bool(value) and not (value.startswith("<") and value.endswith(">"))

    @model_validator(mode="after")
    def validate_langsmith_configuration(self) -> Self:
        if self.langsmith_tracing and not self.has_langsmith_api_key:
            raise ValueError("LANGSMITH_API_KEY is required when LANGSMITH_TRACING=true")
        return self

    @field_validator("langsmith_endpoint")
    @classmethod
    def normalize_langsmith_endpoint(cls, value: str) -> str:
        parts = urlsplit(value.strip())
        if not parts.scheme or not parts.netloc:
            raise ValueError("LANGSMITH_ENDPOINT must be an absolute URL")
        return urlunsplit(
            (
                parts.scheme.lower(),
                parts.netloc.lower(),
                parts.path,
                parts.query,
                parts.fragment,
            )
        )

    @model_validator(mode="after")
    def validate_llm_fallback(self) -> Self:
        if (
            self.llm_fallback_provider is not None
            and self.llm_provider == self.llm_fallback_provider
        ):
            raise ValueError("llm_fallback_provider must differ from llm_provider")
        return self

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        if _selected_configuration_source() == "dotenv":
            return init_settings, dotenv_settings
        return init_settings, env_settings

    @property
    def configuration_source(self) -> ConfigurationSource:
        return _selected_configuration_source()

    @property
    def dotenv_path(self) -> Path | None:
        if self.configuration_source == "dotenv":
            return BACKEND_ENV_FILE
        return None

    @model_validator(mode="after")
    def validate_conversation_lease(self) -> Self:
        maximum_run_seconds = max(
            self.llm_timeout,
            self.agent_run_timeout,
        )
        if self.conversation_lease_seconds <= maximum_run_seconds:
            raise ValueError("conversation_lease_seconds must be greater than llm_timeout")
        return self

    @property
    def auth_cookie_secure(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def validate_timeout_layers(self) -> Self:
        if self.tool_timeout <= self.tool_request_timeout:
            raise ValueError("tool_timeout must be greater than tool_request_timeout")
        if self.mcp_timeout > self.tool_timeout:
            raise ValueError("mcp_timeout must not exceed tool_timeout")

        retry_wait_seconds = self.tool_retry_base_delay * (2 ** (self.tool_max_attempts - 1) - 1)
        single_phase_budget = (
            self.tool_request_timeout * self.tool_max_attempts + retry_wait_seconds
        )
        sequential_weather_budget = single_phase_budget * 2
        if self.tool_timeout < sequential_weather_budget:
            raise ValueError("tool_timeout must cover two sequential weather request budgets")

        if self.agent_run_timeout <= self.tool_timeout:
            raise ValueError("agent_run_timeout must be greater than tool_timeout")

        maximum_run_seconds = max(
            self.llm_timeout,
            self.agent_run_timeout,
        )
        if self.conversation_lease_seconds <= maximum_run_seconds:
            raise ValueError("conversation_lease_seconds must exceed all run timeouts")
        return self

    @model_validator(mode="after")
    def validate_llm_pricing(self) -> Self:
        if (self.llm_input_cost_per_million_usd is None) != (
            self.llm_output_cost_per_million_usd is None
        ):
            raise ValueError(
                "llm_input_cost_per_million_usd and "
                "llm_output_cost_per_million_usd must be configured together"
            )
        return self

    @field_validator("app_timezone")
    @classmethod
    def validate_app_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {value}") from exc
        return value


settings = Settings()
