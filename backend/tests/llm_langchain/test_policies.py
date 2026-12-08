import asyncio

import pytest
from langchain_core.exceptions import ModelAPIError, ModelTimeoutError
from langchain_core.runnables import RunnableLambda

from app.llm_langchain.policies import (
    with_retry_policy,
    with_transient_fallback,
)


@pytest.mark.anyio
async def test_retry_policy_retries_transient_error() -> None:
    attempts = 0

    async def call(value: str) -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ModelTimeoutError("timed out")
        return f"ok:{value}"

    runnable = with_retry_policy(RunnableLambda(call), max_retries=1)

    assert await runnable.ainvoke("request") == "ok:request"
    assert attempts == 2


@pytest.mark.anyio
async def test_retry_policy_does_not_retry_non_transient_error() -> None:
    attempts = 0

    async def call(_: str) -> str:
        nonlocal attempts
        attempts += 1
        raise ModelAPIError("invalid request")

    runnable = with_retry_policy(RunnableLambda(call), max_retries=3)

    with pytest.raises(ModelAPIError):
        await runnable.ainvoke("request")

    assert attempts == 1


@pytest.mark.anyio
async def test_retry_policy_does_not_retry_cancellation() -> None:
    attempts = 0

    async def call(_: str) -> str:
        nonlocal attempts
        attempts += 1
        raise asyncio.CancelledError

    runnable = with_retry_policy(RunnableLambda(call), max_retries=3)

    with pytest.raises(asyncio.CancelledError):
        await runnable.ainvoke("request")

    assert attempts == 1


@pytest.mark.anyio
async def test_transient_fallback_uses_fallback_after_primary_timeout() -> None:
    async def primary_call(_: str) -> str:
        raise ModelTimeoutError("timed out")

    async def fallback_call(value: str) -> str:
        return f"fallback:{value}"

    runnable = with_transient_fallback(
        RunnableLambda(primary_call),
        RunnableLambda(fallback_call),
    )

    assert await runnable.ainvoke("request") == "fallback:request"


@pytest.mark.anyio
async def test_transient_fallback_does_not_handle_invalid_request() -> None:
    fallback_attempts = 0

    async def primary_call(_: str) -> str:
        raise ModelAPIError("invalid request")

    async def fallback_call(value: str) -> str:
        nonlocal fallback_attempts
        fallback_attempts += 1
        return value

    runnable = with_transient_fallback(
        RunnableLambda(primary_call),
        RunnableLambda(fallback_call),
    )

    with pytest.raises(ModelAPIError):
        await runnable.ainvoke("request")

    assert fallback_attempts == 0


@pytest.mark.parametrize("max_retries", [-1, 6])
def test_retry_policy_rejects_out_of_range_configuration(max_retries: int) -> None:
    with pytest.raises(ValueError, match="between 0 and 5"):
        with_retry_policy(
            RunnableLambda(lambda value: value),
            max_retries=max_retries,
        )
