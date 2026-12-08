from langchain_core.messages.ai import UsageMetadata


class LangChainProviderError(Exception):
    """上游模型调用失败。"""


class LangChainTimeoutError(LangChainProviderError):
    """模型等待超时。"""


class LangChainOutputTruncatedError(LangChainProviderError):
    def __init__(
        self,
        message: str,
        *,
        usage: UsageMetadata | None = None,
    ) -> None:
        super().__init__(message)
        self.usage = usage


class LangChainResponseError(LangChainProviderError):
    """上游返回成功，但响应不满足应用契约。"""


class LangChainInvalidRequestError(Exception):
    """应用自身构造了非法模型请求。"""


class LangChainNotConfiguredError(Exception):
    """LangChain Agent runtime is not configured."""


class LangChainStructuredOutputError(LangChainResponseError):
    def __init__(
        self,
        message: str,
        *,
        usage: UsageMetadata | None = None,
    ) -> None:
        super().__init__(message)
        self.usage = usage
