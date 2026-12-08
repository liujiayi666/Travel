import asyncio
from collections.abc import AsyncGenerator
from typing import Any, Protocol, cast

import openai
from langchain_core.exceptions import (
    ModelConnectionError,
    ModelRateLimitError,
    ModelTimeoutError,
)
from langchain_core.messages import AIMessageChunk
from langchain_core.runnables import Runnable

from app.llm_langchain.errors import LangChainResponseError

TRANSIENT_LLM_ERRORS = (
    ModelTimeoutError,
    ModelConnectionError,
    ModelRateLimitError,
    openai.APITimeoutError,
    openai.APIConnectionError,
    openai.RateLimitError,
)


def with_retry_policy[InputT, OutputT](
    runnable: Runnable[InputT, OutputT],
    *,
    max_retries: int,
) -> Runnable[InputT, OutputT]:
    if not 0 <= max_retries <= 5:
        raise ValueError("max_retries must be between 0 and 5")

    return runnable.with_retry(
        retry_if_exception_type=TRANSIENT_LLM_ERRORS,
        wait_exponential_jitter=True,
        stop_after_attempt=max_retries + 1,
    )


def with_transient_fallback[InputT, OutputT](
    primary: Runnable[InputT, OutputT],
    fallback: Runnable[InputT, OutputT],
) -> Runnable[InputT, OutputT]:
    return primary.with_fallbacks(
        [fallback],
        exceptions_to_handle=TRANSIENT_LLM_ERRORS,
    )


class _AsyncClosable(Protocol):
    async def aclose(self) -> None: ...


async def astream_with_safe_retry[InputT](
    runnable: Runnable[InputT, AIMessageChunk],
    input_: InputT,
    *,
    max_retries: int,
    **kwargs: Any,
) -> AsyncGenerator[AIMessageChunk, None]:
    if not 0 <= max_retries <= 5:
        raise ValueError("max_retries must be between 0 and 5")

    for attempt in range(max_retries + 1):
        emitted_chunk = False
        stream = runnable.astream(input_, **kwargs)

        try:
            async for chunk in stream:
                if not isinstance(chunk, AIMessageChunk):
                    raise TypeError("model stream returned a non-AI message chunk")

                emitted_chunk = True
                yield chunk

            if emitted_chunk:
                return

            if attempt >= max_retries:
                raise LangChainResponseError("model stream returned no chunks")

        except TRANSIENT_LLM_ERRORS:
            if emitted_chunk or attempt >= max_retries:
                raise

        finally:
            close = getattr(stream, "aclose", None)
            if callable(close):
                await cast(_AsyncClosable, stream).aclose()

        await asyncio.sleep(min(0.25 * (2**attempt), 2.0))
