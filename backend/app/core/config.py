from decimal import Decimal
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class RemoteMcpServerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    server_id: str = Field(
        pattern=r"^[a-z][a-z0-9_]{0,31}$",
    )
    url: str = Field(min_length=1)
    auth_token: SecretStr
    allowed_tools: frozenset[str]
    parallel_safe_tools: frozenset[str] = frozenset()
    max_sse_event_bytes: int = Field(
        default=1_048_576,
        ge=1,
        le=4_194_304,
    )

    @model_validator(mode="after")
    def validate_remote_server_policy(self) -> Self:
        token = self.auth_token.get_secret_value()

        if not token or any(character.isspace() for character in token):
            raise ValueError("auth_token must be a non-blank bearer token")

        if not self.allowed_tools:
            raise ValueError("allowed_tools must not be empty")

        unsafe_parallel_tools = self.parallel_safe_tools - self.allowed_tools
        if unsafe_parallel_tools:
            raise ValueError("parallel_safe_tools must be a subset of allowed_tools")

        return self


class Settings(BaseSettings):
    app_env: Literal["development", "test", "production"] = "development"
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Travel Copilot"
    database_url: str = "postgresql+psycopg_async://travel:travel@localhost:5432/travel"
    session_ttl_days: int = 7
    auth_cookie_name: str = "session"
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    frontend_origin: str = "http://localhost:5173"

    llm_provider: Literal["deepseek", "glm", "gemini"] = "deepseek"
    llm_timeout: float = Field(default=30.0, gt=0)
    llm_max_retries: int = 0
    chat_context_max_messages: int = Field(default=40, gt=0)
    chat_context_max_chars: int = Field(default=16_000, gt=0)
    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    deepseek_max_token: int = 1000

    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6-astra"

    glm_api_key: SecretStr | None = None
    glm_model: str = "glm-5.3-flash"
    glm_base_url: str = "https://open.bigmodel.cn/api/paas/v4"
    glm_max_token: int = 1000

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_max_token: int = 1000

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
    mcp_max_tools: int = Field(default=10, ge=1, le=100)
    mcp_remote_servers: tuple[RemoteMcpServerSettings, ...] = ()
    mcp_max_remote_servers: int = Field(default=4, ge=1, le=8)
    mcp_max_total_tools: int = Field(default=20, ge=1, le=100)

    agent_run_timeout: float = Field(default=60.0, gt=0)
    agent_max_steps: int = Field(default=5, ge=1, le=10)

    agent_max_total_tokens: int = Field(default=30_000, gt=0)

    llm_input_cost_per_million_usd: Decimal | None = Field(default=None, ge=0)
    llm_output_cost_per_million_usd: Decimal | None = Field(default=None, ge=0)
    agent_max_tool_calls_per_step: int = Field(default=4, ge=1, le=8)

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

    @model_validator(mode="after")
    def validate_remote_mcp_servers(self) -> Self:
        if len(self.mcp_remote_servers) > self.mcp_max_remote_servers:
            raise ValueError("too many remote MCP servers are configured")

        server_ids = [server.server_id for server in self.mcp_remote_servers]
        if len(server_ids) != len(set(server_ids)):
            raise ValueError("remote MCP server_id values must be unique")

        return self


settings = Settings()
