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

4. Tag syntax, used by models that were trained on their own tool format
   (for example muse-glimmer, Qwen, Hermes, Llama) and ignore the ``Action:``
   instruction::

       <tool name="calculator">{"expression": "5*7"}</tool>
       <tool-name="calculator">("expression": "5*7")</tool>
       <tool_call>{"name": "calculator", "arguments": {"expression": "5*7"}}</tool_call>
       <function=calculator>{"expression": "5*7"}</function>
       <invoke name="calculator"><parameter name="expression">5*7</parameter></invoke>

   Typographic quotes (“ ” ‘ ’ „) and arguments in ``( )`` instead of ``{ }``
   are accepted.

``<think>...</think>`` blocks of reasoning models are removed before parsing.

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
_THINK_RE = re.compile(r"<(think|thinking|reasoning)>.*?</\1>\s*", re.DOTALL | re.IGNORECASE)
_SMART_QUOTES = str.maketrans({"\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
                               "\u00ab": '"', "\u00bb": '"',
                               "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'"})
_Q = "[\"'\u201c\u201d\u201e\u2018\u2019]?"
# Opening tags that name the tool in the tag itself.
_NAMED_TAG_RE = re.compile(
    r"<\s*(?P<tag>tool|function|invoke|tool_call|tool-call|call)"
    r"(?:\s*[-_ ]?\s*name)?\s*=\s*" + _Q + r"(?P<name>[A-Za-z_][\w\-\.]*)" + _Q + r"\s*(?P<selfclose>/)?\s*>",
    re.IGNORECASE,
)
# Opening tags whose body is a JSON object with "name"/"tool" and "arguments".
_JSON_TAG_RE = re.compile(r"<\|?\s*(?P<tag>tool_call|tool-call|toolcall|function_call|tool)\s*\|?>", re.IGNORECASE)
_PARAM_RE = re.compile(
    r"<\s*parameter\s+name\s*=\s*" + _Q + r"(?P<k>[A-Za-z_][\w\-]*)" + _Q + r"\s*>(?P<v>.*?)</\s*parameter\s*>",
    re.DOTALL | re.IGNORECASE,
)


def strip_thinking(text: str) -> str:
    """Remove ``<think>...</think>`` blocks (and an unclosed leading one)."""
    text = _THINK_RE.sub("", text or "")
    low = text.lstrip().lower()
    if low.startswith("<think>") and "</think>" not in low:
        return ""
    return text


def ascii_quotes(text: str) -> str:
    """Replace typographic quotes by ASCII quotes (only used for parsing)."""
    return text.translate(_SMART_QUOTES)


def _delimiter_quotes(text: str) -> str:
    """Use ASCII quotes when the model wrote typographic quotes as JSON delimiters.

    If the text already contains ASCII double quotes, those are the delimiters
    and typographic quotes are content (e.g. German „Hallo“ in a string)."""
    if '"' in text:
        return text
    return ascii_quotes(text)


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
    # JSON members without the braces: "expression": "5*7", "x": 1
    if re.match(r'^"[^"]+"\s*:', inner):
        try:
            obj = json.loads("{" + inner + "}")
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
        m = re.match(r"^[\"']?([A-Za-z_][\w\-]*)[\"']?\s*[=:]\s*(.*)$", part, re.DOTALL)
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


def _find_tag(text: str):
    """Return (kind, match) of the first tool tag in text, or None."""
    found = []
    for kind, rx in (("named", _NAMED_TAG_RE), ("json", _JSON_TAG_RE)):
        m = rx.search(text)
        if m:
            found.append((m.start(), kind, m))
    if not found:
        return None
    found.sort(key=lambda f: (f[0], f[1] != "named"))
    return found[0][1], found[0][2]


def find_tag_start(text: str) -> Optional[int]:
    """Position of the first tool tag (``<tool name=...>`` and similar) or None."""
    hit = _find_tag(text or "")
    return hit[1].start() if hit else None


def _tag_body(text: str, m: "re.Match") -> str:
    """Text after the opening tag up to its closing tag (or the end)."""
    tag = m.group("tag").lower()
    rest = text[m.end():]
    close = re.search(r"</\s*\|?\s*(?:%s|tool|function|invoke|tool_call|tool-call)\s*\|?\s*>" % re.escape(tag),
                      rest, re.IGNORECASE)
    body = rest[:close.start()] if close else rest
    body = body.strip()
    if body.endswith("/"):  # "(...)/</tool>" seen with some models
        body = body[:-1].rstrip()
    if body.startswith("```"):
        body = _strip_fence(body)
    return body


def _args_from_body(body: str) -> Tuple[Dict[str, Any], List[Any]]:
    if not body:
        return {}, []
    params = _PARAM_RE.findall(body)
    if params:
        return {k: _loose_value(v) for k, v in params}, []
    if body[0] in "({[":
        try:
            segment, _ = extract_balanced(body, 0)
        except ToolCallParseError:
            segment = body
        if segment.startswith("{"):
            try:
                obj = json.loads(segment)
                if isinstance(obj, dict):
                    # {"arguments": {...}} wrappers are unwrapped
                    for key in ("arguments", "args", "parameters", "input"):
                        if set(obj) == {key} and isinstance(obj[key], dict):
                            return obj[key], []
                    return obj, []
            except ValueError:
                pass
        inner = segment[1:-1] if segment[-1:] in ")}]" else segment[1:]
        return parse_call_arguments(inner)
    return parse_call_arguments(body)


def parse_tag_call(text: str) -> Optional[ToolCall]:
    """
    Parse a tool call written as a tag, e.g. ``<tool name="calculator">{...}</tool>``.
    Returns None if the text contains no tool tag.
    """
    text = strip_thinking(text or "")
    hit = _find_tag(text)
    if hit is None:
        return None
    kind, m = hit
    raw_end = m.end()
    if kind == "named":
        name = m.group("name").rstrip(".")
        body = "" if m.group("selfclose") else _delimiter_quotes(_tag_body(text, m))
        kwargs, positional = _args_from_body(body)
        return ToolCall(name=name, arguments=kwargs, positional=positional, raw=text[m.start():raw_end + len(body)])
    body = _delimiter_quotes(_tag_body(text, m))
    if not body.startswith("{"):
        # "<tool>calculator(expression='5*7')</tool>" or "<tool>calculator {...}</tool>"
        nm = NAME_RE.match(body)
        if not nm:
            raise ToolCallParseError("tool tag contains neither a JSON object nor a tool name")
        kwargs, positional = _args_from_body(body[nm.end():].strip())
        return ToolCall(name=nm.group(0).rstrip("."), arguments=kwargs, positional=positional, raw=body)
    segment, _ = extract_balanced(body, 0)
    try:
        obj = json.loads(segment)
    except ValueError as e:
        raise ToolCallParseError(f"invalid JSON in tool tag: {e}") from None
    if not isinstance(obj, dict):
        raise ToolCallParseError("tool tag must contain a JSON object")
    if "function" in obj and isinstance(obj["function"], dict):  # OpenAI style
        obj = obj["function"]
    return _from_json_object(obj, segment)


def parse_action(text: str) -> Optional[ToolCall]:
    """
    Return the first tool call in ``text`` or None if the text has neither an
    ``Action:`` line nor a tool tag. Raises ToolCallParseError for a malformed action.
    """
    text = strip_thinking(text or "")
    start = find_action_start(text)
    tag_start = find_tag_start(text)
    if start is None or (tag_start is not None and tag_start < start):
        return parse_tag_call(text) if tag_start is not None else None
    rest = _delimiter_quotes(text[start:])
    if rest.lstrip().startswith("<") and find_tag_start(rest) is not None:
        return parse_tag_call(rest)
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
    """True if an ``Action:`` line or a tool tag appears before any ``Final Answer:``."""
    text = strip_thinking(text or "")
    starts = [p for p in (find_action_start(text), find_tag_start(text)) if p is not None]
    if not starts:
        return False
    a = min(starts)
    f = text.find("Final Answer:")
    return f < 0 or a < f


__all__ = [
    "ToolCall", "ToolCallParseError", "parse_action", "parse_tag_call", "parse_call_arguments",
    "bind_positional", "extract_balanced", "split_top_level", "action_precedes_final",
    "strip_thinking", "ascii_quotes", "find_tag_start",
]
