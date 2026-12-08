import pytest
from langchain_core.messages.ai import UsageMetadata

from app.agent.errors import AgentTokenBudgetExceededError
from app.llm_langchain.budget import add_usage_with_budget


def _usage(*, input_tokens: int, output_tokens: int) -> UsageMetadata:
    return UsageMetadata(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
    )


def test_add_usage_with_budget_accumulates_langchain_usage() -> None:
    total = add_usage_with_budget(
        None,
        _usage(input_tokens=3, output_tokens=5),
        max_total_tokens=20,
        steps=1,
    )
    combined = add_usage_with_budget(
        total,
        _usage(input_tokens=4, output_tokens=6),
        max_total_tokens=20,
        steps=2,
    )

    assert combined["input_tokens"] == 7
    assert combined["output_tokens"] == 11
    assert combined["total_tokens"] == 18


def test_add_usage_with_budget_fails_before_accepting_over_budget_usage() -> None:
    total = _usage(input_tokens=5, output_tokens=5)

    with pytest.raises(AgentTokenBudgetExceededError) as exc_info:
        add_usage_with_budget(
            total,
            _usage(input_tokens=6, output_tokens=5),
            max_total_tokens=20,
            steps=2,
        )

    assert exc_info.value.max_total_tokens == 20
    assert exc_info.value.input_tokens == 11
    assert exc_info.value.output_tokens == 10
    assert exc_info.value.steps == 2


@pytest.mark.parametrize(
    ("max_total_tokens", "steps"),
    [(0, 1), (1, 0)],
)
def test_add_usage_with_budget_rejects_invalid_configuration(
    max_total_tokens: int,
    steps: int,
) -> None:
    with pytest.raises(ValueError):
        add_usage_with_budget(
            None,
            _usage(input_tokens=1, output_tokens=1),
            max_total_tokens=max_total_tokens,
            steps=steps,
        )
