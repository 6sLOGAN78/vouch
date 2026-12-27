"""Local validation of the JSON Schema subset used by the agents."""

import math

from .client import Object


def matches(value: object, schema: Object) -> bool:
    kinds = schema.get("type")
    if isinstance(kinds, str):
        kinds = [kinds]
    if "enum" in schema and not any(
        value == option and isinstance(value, bool) == isinstance(option, bool) for option in schema["enum"]
    ):
        return False

    if isinstance(value, dict):
        kind = "object"
        properties = schema.get("properties", {})
        if not value.keys() >= set(schema.get("required", [])):
            return False
        if schema.get("additionalProperties") is False and value.keys() - properties.keys():
            return False
        for name, item in value.items():
            if name in properties and not matches(item, properties[name]):
                return False
    elif isinstance(value, list):
        kind = "array"
        if len(value) > schema.get("maxItems", math.inf):
            return False
        if "items" in schema and not all(matches(item, schema["items"]) for item in value):
            return False
    elif isinstance(value, str):
        kind = "string"
        if len(value) > schema.get("maxLength", math.inf):
            return False
    elif isinstance(value, bool):
        kind = "boolean"
    elif isinstance(value, int):
        kind = "integer"
    elif isinstance(value, float):
        if not math.isfinite(value):
            return False
        kind = "integer" if value.is_integer() else "number"
    elif value is None:
        kind = "null"
    else:
        return False
    return kinds is None or kind in kinds or (kind == "integer" and "number" in kinds)
