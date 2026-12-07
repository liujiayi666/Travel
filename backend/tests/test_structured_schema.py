from copy import deepcopy

import pytest

from app.llm.errors import LlmInvalidRequestError
from app.llm.structured_schema import to_strict_json_schema


def assert_strict_objects(node: object) -> None:
    if not isinstance(node, dict):
        return

    assert "default" not in node

    properties = node.get("properties")
    if isinstance(properties, dict):
        assert node.get("additionalProperties") is False
        assert node.get("required") == list(properties.keys())

    for value in node.values():
        assert_strict_objects(value)


def test_strict_schema_normalizes_nested_defs_refs_and_any_of() -> None:
    schema = {
        "type": "object",
        "properties": {
            "item": {"$ref": "#/$defs/item"},
            "note": {
                "anyOf": [
                    {"type": "string"},
                    {"type": "null"},
                ],
                "default": None,
            },
        },
        "$defs": {
            "item": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                },
            }
        },
    }
    original = deepcopy(schema)

    strict = to_strict_json_schema(schema)

    assert strict["required"] == ["item", "note"]
    assert strict["$defs"]["item"]["required"] == ["name"]
    assert strict["$defs"]["item"]["additionalProperties"] is False
    assert schema == original
    assert_strict_objects(strict)


def test_strict_schema_rejects_dictionary_additional_properties() -> None:
    with pytest.raises(
        LlmInvalidRequestError,
        match="Dictionary/map schemas",
    ):
        to_strict_json_schema(
            {
                "type": "object",
                "properties": {
                    "metadata": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    }
                },
            }
        )


def test_strict_schema_rejects_unsupported_union_keyword() -> None:
    with pytest.raises(
        LlmInvalidRequestError,
        match="oneOf",
    ):
        to_strict_json_schema(
            {
                "type": "object",
                "properties": {
                    "value": {
                        "oneOf": [
                            {"type": "string"},
                            {"type": "null"},
                        ]
                    }
                },
            }
        )


def test_strict_schema_rejects_tuple_arrays() -> None:
    with pytest.raises(
        LlmInvalidRequestError,
        match="Tuple-style",
    ):
        to_strict_json_schema(
            {
                "type": "object",
                "properties": {
                    "pair": {
                        "type": "array",
                        "items": [
                            {"type": "string"},
                            {"type": "integer"},
                        ],
                    }
                },
            }
        )
