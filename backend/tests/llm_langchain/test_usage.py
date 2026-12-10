from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.llm_langchain.usage import LlmPricing, LlmUsage


def test_usage_totals_tokens_and_estimates_cost() -> None:
    usage = LlmUsage(input_tokens=1_000_000, output_tokens=500_000)
    pricing = LlmPricing(
        input_usd_per_million=Decimal(2),
        output_usd_per_million=Decimal(4),
    )

    assert usage.total_tokens == 1_500_000
    assert pricing.estimate_cost(usage) == Decimal("4.0")


@pytest.mark.parametrize(
    "payload",
    [
        {"input_tokens": -1, "output_tokens": 0},
        {"input_tokens": 0, "output_tokens": -1},
    ],
)
def test_usage_rejects_negative_tokens(payload: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        LlmUsage.model_validate(payload)
