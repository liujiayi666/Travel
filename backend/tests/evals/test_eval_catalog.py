from tests.evals.dataset import (
    AGENT_EVAL_CASES,
    CASE_BY_ID,
    CASE_CATALOG,
)


def test_eval_catalog_is_unique_and_contains_every_agent_case() -> None:
    catalog_ids = [case.case_id.value for case in CASE_CATALOG]
    agent_ids = {case.case_id for case in AGENT_EVAL_CASES}

    assert len(catalog_ids) == len(set(catalog_ids))
    assert agent_ids.issubset(CASE_BY_ID)
