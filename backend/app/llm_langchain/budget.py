from langchain_core.messages.ai import UsageMetadata, add_usage

from app.agent.errors import AgentTokenBudgetExceededError


def add_usage_with_budget(
    total: UsageMetadata | None,
    current: UsageMetadata,
    *,
    max_total_tokens: int,
    steps: int,
) -> UsageMetadata:
    if max_total_tokens < 1:
        raise ValueError("max_total_tokens must be positive")
    if steps < 1:
        raise ValueError("steps must be positive")

    combined = add_usage(total, current)
    input_tokens = combined["input_tokens"]
    output_tokens = combined["output_tokens"]

    if input_tokens + output_tokens > max_total_tokens:
        raise AgentTokenBudgetExceededError(
            max_total_tokens=max_total_tokens,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            steps=steps,
        )

    return combined
