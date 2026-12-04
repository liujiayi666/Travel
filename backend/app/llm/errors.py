from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.llm.contracts import LlmUsage


class LlmProviderError(Exception):
    pass


class LlmTimeoutError(LlmProviderError):
    pass


class LlmOutputTruncatedError(LlmProviderError):
    def __init__(
        self,
        message: str,
        *,
        usage: "LlmUsage | None" = None,
    ) -> None:
        super().__init__(message)
        self.usage = usage


class LlmInvalidRequestError(Exception):
    pass


class LlmNotConfiguredError(Exception):
    pass


class LlmNotSupportedProvider(Exception):
    pass
