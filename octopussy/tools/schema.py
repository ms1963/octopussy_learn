"""
JSON Schema helpers for tools (stdlib only).

Tool input schemas follow JSON Schema 2020-12 as required by MCP 2026-07-28
(`inputSchema` must be an object schema). This module

- derives a schema from a Python function signature (type hints + docstring),
- validates and coerces a tool-call argument object against a schema.

The validator covers the keywords tools need in practice: type, properties,
required, additionalProperties, enum, items, minimum/maximum, minLength/
maxLength. Unknown keywords are ignored (never a reason to reject a call).
"""

import inspect
import re
import typing
from typing import Any, Callable, Dict, List, Optional, Tuple

JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"

_PY_TO_JSON = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    dict: "object",
    list: "array",
    tuple: "array",
}


class ToolArgumentError(ValueError):
    """Raised when tool-call arguments do not match the tool's input schema."""


def annotation_to_schema(annotation: Any) -> Dict[str, Any]:
    """Map a Python type hint to a JSON Schema fragment."""
    if annotation is inspect.Parameter.empty or annotation is Any:
        return {}
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Union:
        non_none = [a for a in args if a is not type(None)]
        if len(non_none) == 1:
            return annotation_to_schema(non_none[0])
        return {"anyOf": [annotation_to_schema(a) for a in non_none]}
    if origin in (list, List, tuple):
        schema: Dict[str, Any] = {"type": "array"}
        if args and args[0] is not Ellipsis:
            item = annotation_to_schema(args[0])
            if item:
                schema["items"] = item
        return schema
    if origin in (dict, Dict):
        return {"type": "object"}
    if origin is typing.Literal:
        return {"enum": list(args)}
    if annotation in _PY_TO_JSON:
        return {"type": _PY_TO_JSON[annotation]}
    return {}


_ARGS_HEADER = re.compile(r"^\s*(Args|Arguments|Parameters|Params)\s*:\s*$", re.IGNORECASE)
_ARG_LINE = re.compile(r"^\s*(\w+)\s*(?:\([^)]*\))?\s*:\s*(.+)$")


def parse_docstring_params(doc: str) -> Dict[str, str]:
    """Extract per-parameter descriptions from a Google-style "Args:" section."""
    out: Dict[str, str] = {}
    if not doc:
        return out
    in_args = False
    current = None
    for line in doc.splitlines():
        if _ARGS_HEADER.match(line):
            in_args = True
            continue
        if not in_args:
            continue
        if line.strip() == "" or re.match(r"^\s*(Returns|Raises|Yields|Example)s?\s*:", line):
            if out:
                in_args = False
            continue
        m = _ARG_LINE.match(line)
        if m and len(line) - len(line.lstrip()) <= 8:
            current = m.group(1)
            out[current] = m.group(2).strip()
        elif current:
            out[current] += " " + line.strip()
    return out


def schema_from_function(fn: Callable[..., Any], param_descriptions: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Build an MCP-conformant `inputSchema` (object schema) from a function."""
    sig = inspect.signature(fn)
    try:
        hints = typing.get_type_hints(fn)
    except Exception:
        hints = {}
    docs = parse_docstring_params(fn.__doc__ or "")
    docs.update(param_descriptions or {})
    properties: Dict[str, Any] = {}
    required: List[str] = []
    for name, param in sig.parameters.items():
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        prop = annotation_to_schema(hints.get(name, param.annotation))
        if not prop:
            prop = {"type": "string"}
        if name in docs:
            prop["description"] = docs[name]
        if param.default is inspect.Parameter.empty:
            required.append(name)
        elif param.default is not None and isinstance(param.default, (str, int, float, bool)):
            prop["default"] = param.default
        properties[name] = prop
    schema: Dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    schema["additionalProperties"] = False
    return schema


def normalize_input_schema(parameters: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Accept either a full object schema or the legacy Octopussy property map
    (``{"x": {"type": "string", "required": True}}``) and return a valid
    JSON Schema object. The legacy boolean ``required`` inside properties is
    not valid JSON Schema and is lifted into the top-level ``required`` list.
    """
    parameters = dict(parameters or {})
    if parameters.get("type") == "object" and ("properties" in parameters or len(parameters) == 1):
        schema = dict(parameters)
        schema["properties"] = {k: dict(v) for k, v in (schema.get("properties") or {}).items()}
        for v in schema["properties"].values():
            if isinstance(v.get("required"), bool):
                del v["required"]
        return schema
    properties: Dict[str, Any] = {}
    required: List[str] = []
    for name, spec in parameters.items():
        spec = dict(spec) if isinstance(spec, dict) else {"type": "string"}
        req = spec.pop("required", False)
        if req is True:
            required.append(name)
        properties[name] = spec
    schema = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


def _coerce(value: Any, expected: str) -> Tuple[bool, Any]:
    """Lenient coercion of common LLM mistakes (e.g. "5" for an integer)."""
    try:
        if expected == "integer" and isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
            return True, int(value.strip())
        if expected == "integer" and isinstance(value, float) and value.is_integer():
            return True, int(value)
        if expected == "number" and isinstance(value, str):
            return True, float(value.strip())
        if expected == "boolean" and isinstance(value, str) and value.strip().lower() in ("true", "false"):
            return True, value.strip().lower() == "true"
        if expected == "string" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True, str(value)
    except ValueError:
        pass
    return False, value


def _type_ok(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "null":
        return value is None
    return True


def _validate_value(value: Any, schema: Dict[str, Any], path: str) -> Any:
    if not isinstance(schema, dict):
        return value
    expected = schema.get("type")
    if isinstance(expected, list):
        if not any(_type_ok(value, t) for t in expected):
            raise ToolArgumentError(f"{path}: expected one of {expected}, got {type(value).__name__}")
    elif expected:
        if not _type_ok(value, expected):
            ok, coerced = _coerce(value, expected)
            if not ok:
                raise ToolArgumentError(f"{path}: expected {expected}, got {type(value).__name__}")
            value = coerced
    if "enum" in schema and value not in schema["enum"]:
        raise ToolArgumentError(f"{path}: value {value!r} not in {schema['enum']}")
    if isinstance(value, str):
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            raise ToolArgumentError(f"{path}: longer than {schema['maxLength']} characters")
        if "minLength" in schema and len(value) < schema["minLength"]:
            raise ToolArgumentError(f"{path}: shorter than {schema['minLength']} characters")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            raise ToolArgumentError(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            raise ToolArgumentError(f"{path}: above maximum {schema['maximum']}")
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        value = [_validate_value(v, schema["items"], f"{path}[{i}]") for i, v in enumerate(value)]
    if isinstance(value, dict) and (schema.get("properties") or schema.get("required")):
        value = validate_arguments(value, schema, path)
    return value


def validate_arguments(arguments: Any, schema: Dict[str, Any], path: str = "arguments") -> Dict[str, Any]:
    """Validate (and leniently coerce) a tool-call argument object."""
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ToolArgumentError(f"{path}: must be an object with named parameters")
    props = schema.get("properties") or {}
    missing = [r for r in schema.get("required", []) if r not in arguments]
    if missing:
        raise ToolArgumentError(f"{path}: missing required parameter(s): {', '.join(missing)}")
    extra = [k for k in arguments if k not in props]
    if extra and schema.get("additionalProperties") is False:
        raise ToolArgumentError(
            f"{path}: unknown parameter(s): {', '.join(extra)}; allowed: {', '.join(props) or 'none'}"
        )
    out = {}
    for key, value in arguments.items():
        out[key] = _validate_value(value, props.get(key, {}), f"{path}.{key}")
    return out
