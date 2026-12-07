from copy import deepcopy
from typing import Any

from app.llm.errors import LlmInvalidRequestError

_UNSUPPORTED_SCHEMA_KEYWORDS = frozenset(
    {
        "allOf",
        "contains",
        "contentSchema",
        "dependentRequired",
        "dependentSchemas",
        "discriminator",
        "if",
        "else",
        "maxContains",
        "minContains",
        "not",
        "oneOf",
        "patternProperties",
        "prefixItems",
        "propertyNames",
        "then",
        "unevaluatedProperties",
    }
)


def to_strict_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    strict_schema = deepcopy(schema)
    _normalize_strict_schema(strict_schema)

    if strict_schema.get("type") != "object":
        raise LlmInvalidRequestError("Strict JSON Schema must have an object root")

    return strict_schema


def _normalize_strict_schema(schema: Any) -> None:
    if not isinstance(schema, dict):
        return

    unsupported = _UNSUPPORTED_SCHEMA_KEYWORDS.intersection(schema)
    if unsupported:
        names = ", ".join(sorted(unsupported))
        raise LlmInvalidRequestError(f"Unsupported strict JSON Schema keyword(s): {names}")

    schema.pop("default", None)

    variants = schema.get("anyOf")
    if isinstance(variants, list):
        for variant in variants:
            _normalize_strict_schema(variant)

    items = schema.get("items")
    if isinstance(items, list):
        raise LlmInvalidRequestError("Tuple-style array schemas are not supported in strict mode")
    if isinstance(items, dict):
        _normalize_strict_schema(items)

    additional_properties = schema.get("additionalProperties")
    if isinstance(additional_properties, dict):
        raise LlmInvalidRequestError("Dictionary/map schemas are not supported in strict mode")
    if additional_properties not in (None, True, False):
        raise LlmInvalidRequestError("additionalProperties must be a boolean in strict mode")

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
