from copy import deepcopy
from typing import Any

from app.llm.errors import LlmInvalidRequestError


def to_strict_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    strict_schema = deepcopy(schema)
    _normalize_strict_schema(strict_schema)

    if strict_schema.get("type") != "object":
        raise LlmInvalidRequestError("Strict JSON Schema must have an object root")

    return strict_schema


def _normalize_strict_schema(schema: Any) -> None:
    if not isinstance(schema, dict):
        return

    schema.pop("default", None)

    for keyword in ("anyOf", "oneOf", "allOf"):
        variants = schema.get(keyword)
        if isinstance(variants, list):
            for variant in variants:
                _normalize_strict_schema(variant)

    items = schema.get("items")
    if isinstance(items, dict):
        _normalize_strict_schema(items)

    definitions = schema.get("$defs")
    if isinstance(definitions, dict):
        for definition in definitions.values():
            _normalize_strict_schema(definition)

    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return

    for property_schema in properties.values():
        _normalize_strict_schema(property_schema)

    schema["additionalProperties"] = False
    schema["required"] = list(properties.keys())
