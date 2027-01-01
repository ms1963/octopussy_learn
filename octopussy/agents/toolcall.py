"""
Robust parsing of tool calls from model text.

Accepted forms (first match wins):

1. JSON (preferred, the format the ReACT prompt asks for)::

       Action: {"tool": "calculator", "arguments": {"expression": "(2+3)*4"}}

   optionally inside a ```json fence. ``name``/``args``/``input``/``parameters``
   are accepted as aliases.

2. Name plus JSON input::

       Action: calculator
       Action Input: {"expression": "(2+3)*4"}

3. Function-call syntax (Octopussy 1.x, kept as fallback)::

       Action: calculator(expression='max(1, 2) * (3 + 4)')

   Parsed with balanced brackets that respect quotes, then with Python's
   ``ast`` (literals only, nothing is evaluated). JSON literals
   ``true/false/null`` work too. Positional arguments are bound to the
   schema's parameters in order.

The 1.x parser used ``Action:\\s*(\\w+)\\((.*?)\\)`` which stopped at the first
``)`` and passed the raw string as one positional argument. That is the bug
this module fixes.
"""

import ast
import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

NAME_RE = re.compile(r"[A-Za-z_][\w\-\.]*")
_ACTION_RE = re.compile(r"(?im)^\s*\**\s*action\s*\**\s*:\s*")
_INPUT_RE = re.compile(r"(?im)^\s*\**\s*action[ _]input\s*\**\s*:\s*")
_FENCE_RE = re.compile(r"^```[a-zA-Z0-9_-]*\s*\n?(.*?)\n?```", re.DOTALL)


class ToolCallParseError(ValueError):
    """The text contains an action that cannot be parsed."""


@dataclass
class ToolCall:
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)
    positional: List[Any] = field(default_factory=list)
    raw: str = ""


# ---------------------------------------------------------------------------
# Bracket scanning
# ---------------------------------------------------------------------------

_PAIRS = {"(": ")", "[": "]", "{": "}"}


def extract_balanced(text: str, start: int) -> Tuple[str, int]:
    """
    Return ``(segment, end_index)`` for the bracketed segment that opens at
    ``text[start]``. Quotes (single, double, triple) and backslash escapes are
    respected, so brackets inside strings do not count.
    """
    if start >= len(text) or text[start] not in _PAIRS:
        raise ToolCallParseError("expected an opening bracket")
    stack: List[str] = []
    i = start
    quote: Optional[str] = None
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if text.startswith(quote, i):
                i += len(quote)
                quote = None
                continue
            i += 1
            continue
        if ch in "\"'":
            quote = ch * 3 if text.startswith(ch * 3, i) else ch
            i += len(quote)
            continue
        if ch in _PAIRS:
            stack.append(_PAIRS[ch])
        elif ch in ")]}":
            if not stack or stack[-1] != ch:
                raise ToolCallParseError(f"unbalanced bracket '{ch}' at position {i - start}")
            stack.pop()
            if not stack:
                return text[start:i + 1], i + 1
        i += 1
    raise ToolCallParseError("unclosed bracket or string in tool call")


def split_top_level(text: str, sep: str = ",") -> List[str]:
    """Split on ``sep`` outside of brackets and quotes."""
    parts, buf, depth, quote, i = [], [], 0, None, 0
    while i < len(text):
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < len(text):
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            buf.append(ch)
        elif ch in "([{":
            depth += 1
            buf.append(ch)
        elif ch in ")]}":
            depth -= 1
            buf.append(ch)
        elif ch == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    if "".join(buf).strip():
        parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


# ---------------------------------------------------------------------------
# Literal conversion (no evaluation)
# ---------------------------------------------------------------------------

_NAME_LITERALS = {"true": True, "false": False, "null": None, "none": None,
                  "True": True, "False": False, "None": None}


def _literal(node: ast.AST) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in _NAME_LITERALS:
        return _NAME_LITERALS[node.id]
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_literal(e) for e in node.elts]
    if isinstance(node, ast.Dict):
        return {_literal(k): _literal(v) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        val = _literal(node.operand)
        if isinstance(val, (int, float)):
            return -val if isinstance(node.op, ast.USub) else val
    raise ToolCallParseError(f"only literal values are allowed, got {type(node).__name__}")


def _loose_value(text: str) -> Any:
    text = text.strip()
    for loader in (json.loads, ast.literal_eval):
        try:
            return loader(text)
        except Exception:
            pass
    if text in _NAME_LITERALS:
        return _NAME_LITERALS[text]
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    return text


def parse_call_arguments(inner: str) -> Tuple[Dict[str, Any], List[Any]]:
    """Parse the text between the parentheses of ``name(...)``."""
    inner = inner.strip()
    if not inner:
        return {}, []
    if inner.startswith("{"):
        try:
            obj = json.loads(inner)
            if isinstance(obj, dict):
                return obj, []
        except ValueError:
            pass
    try:
        tree = ast.parse(f"_f({inner})", mode="eval")
        call = tree.body
        if isinstance(call, ast.Call) and not any(isinstance(a, ast.Starred) for a in call.args):
            if any(k.arg is None for k in call.keywords):
                raise ToolCallParseError("**kwargs are not supported in tool calls")
            kwargs = {k.arg: _literal(k.value) for k in call.keywords}
            positional = [_literal(a) for a in call.args]
            if len(positional) == 1 and not kwargs and isinstance(positional[0], dict):
                return positional[0], []
            return kwargs, positional
    except (SyntaxError, ToolCallParseError, ValueError):
        pass
    # Lenient fallback: k=v / k: v pairs split at top-level commas.
    kwargs: Dict[str, Any] = {}
    positional: List[Any] = []
    for part in split_top_level(inner):
        m = re.match(r"^([A-Za-z_]\w*)\s*[=:]\s*(.*)$", part, re.DOTALL)
        if m:
            kwargs[m.group(1)] = _loose_value(m.group(2))
        else:
            positional.append(_loose_value(part))
    return kwargs, positional


# ---------------------------------------------------------------------------
# Action extraction
# ---------------------------------------------------------------------------

def _strip_fence(text: str) -> str:
    text = text.strip()
    m = _FENCE_RE.match(text)
    return m.group(1).strip() if m else text


def _from_json_object(obj: Dict[str, Any], raw: str) -> ToolCall:
    name = obj.get("tool") or obj.get("name") or obj.get("tool_name")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise ToolCallParseError('JSON action needs a "tool" field with the tool name')
    args = None
    for key in ("arguments", "args", "input", "parameters", "params"):
        if key in obj:
            args = obj[key]
            break
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            pass
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ToolCallParseError('"arguments" must be a JSON object')
    return ToolCall(name=name, arguments=args, raw=raw)


def find_action_start(text: str) -> Optional[int]:
    m = _ACTION_RE.search(text)
    return m.end() if m else None


def parse_action(text: str) -> Optional[ToolCall]:
    """
    Return the first tool call in ``text`` or None if the text has no
    ``Action:`` line. Raises ToolCallParseError for a malformed action.
    """
    start = find_action_start(text)
    if start is None:
        return None
    rest = text[start:]
    body = _strip_fence(rest) if rest.lstrip().startswith("```") else rest.lstrip()
    if body.startswith("{"):
        segment, _ = extract_balanced(body, 0)
        try:
            obj = json.loads(segment)
        except ValueError as e:
            raise ToolCallParseError(f"invalid JSON in action: {e}") from None
        if not isinstance(obj, dict):
            raise ToolCallParseError("JSON action must be an object")
        return _from_json_object(obj, segment)

    m = NAME_RE.match(body)
    if not m:
        raise ToolCallParseError("action does not start with a tool name or a JSON object")
    name = m.group(0).rstrip(".")
    after = body[m.end():]
    stripped = after.lstrip(" \t")
    if stripped.startswith("("):
        segment, _ = extract_balanced(stripped, 0)
        kwargs, positional = parse_call_arguments(segment[1:-1])
        return ToolCall(name=name, arguments=kwargs, positional=positional, raw=name + segment)

    im = _INPUT_RE.search(after)
    if im:
        inp = after[im.end():]
        inp = _strip_fence(inp) if inp.lstrip().startswith("```") else inp.strip()
        if inp.startswith("{"):
            segment, _ = extract_balanced(inp, 0)
            try:
                obj = json.loads(segment)
            except ValueError:
                obj, _pos = parse_call_arguments(segment)
            if not isinstance(obj, dict):
                raise ToolCallParseError("Action Input must be a JSON object")
            return ToolCall(name=name, arguments=obj, raw=f"{name} {segment}")
        line = inp.split("\n", 1)[0].strip()
        return ToolCall(name=name, positional=[_loose_value(line)] if line else [], raw=f"{name} {line}")
    # Bare tool name without arguments.
    return ToolCall(name=name, raw=name)


def bind_positional(call: ToolCall, schema: Dict[str, Any]) -> Dict[str, Any]:
    """Merge positional arguments into named ones using the schema order."""
    args = dict(call.arguments)
    if not call.positional:
        return args
    props = list((schema or {}).get("properties", {}).keys())
    required = [p for p in (schema or {}).get("required", []) if p not in args]
    free = [p for p in props if p not in args]
    if len(call.positional) == 1 and len(required) == 1:
        args[required[0]] = call.positional[0]
        return args
    if len(call.positional) > len(free):
        raise ToolCallParseError(
            f"{len(call.positional)} positional arguments, but only {len(free)} parameters: {free}"
        )
    for name, value in zip(free, call.positional):
        args[name] = value
    return args


def action_precedes_final(text: str) -> bool:
    """True if an ``Action:`` line appears before any ``Final Answer:``."""
    a = find_action_start(text)
    f = text.find("Final Answer:")
    return a is not None and (f < 0 or a < f)


__all__ = [
    "ToolCall", "ToolCallParseError", "parse_action", "parse_call_arguments",
    "bind_positional", "extract_balanced", "split_top_level", "action_precedes_final",
]
