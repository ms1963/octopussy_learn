"""
Lightweight, zero-dependency YAML parser and emitter for Octopussy.
Serves as an in-tree replacement for PyYAML (yaml.safe_load and yaml.dump)
when pyyaml is not installed in the environment.
"""

import re
import json
from typing import Any, Dict, List, Optional, Union

def _parse_scalar(val: str) -> Any:
    val = val.strip()
    if not val:
        return ""
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    low = val.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "none", "~"):
        return None
    # Integer
    try:
        if re.match(r"^[-+]?\d+$", val):
            return int(val)
    except ValueError:
        pass
    # Float
    try:
        if re.match(r"^[-+]?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?$", val):
            return float(val)
    except ValueError:
        pass
    # Flow list e.g. [a, b, c]
    if val.startswith("[") and val.endswith("]"):
        items = val[1:-1].split(",")
        return [_parse_scalar(it) for it in items if it.strip()]
    # Flow map e.g. {a: b, c: d}
    if val.startswith("{") and val.endswith("}"):
        try:
            return json.loads(val)
        except Exception:
            pass
    return val

def _count_indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))

def _split_key(text: str):
    """Split "key: value" at the first mapping colon outside quotes (colon + space or end)."""
    quote = None
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == ":" and (i + 1 == len(text) or text[i + 1] in " \t"):
            return text[:i], text[i + 1:]
    return None


def _strip_comment(line: str) -> str:
    """Remove a trailing # comment that is outside quotes."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def safe_load(stream: Union[str, Any]) -> Any:
    """Parse YAML text into Python native dict/list/primitive."""
    if hasattr(stream, "read"):
        text = stream.read()
    else:
        text = str(stream)

    text = text.strip()
    if not text:
        return None

    # Fast track if pure JSON
    if (text.startswith("{") and text.endswith("}")) or (text.startswith("[") and text.endswith("]")):
        try:
            return json.loads(text)
        except Exception:
            pass

    raw_lines = text.splitlines()
    clean_lines = []
    for line in raw_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        # Remove inline comments if not inside quotes
        line = _strip_comment(line)
        if not line.strip():
            continue
        clean_lines.append(line.rstrip())

    if not clean_lines:
        return None

    def parse_block(lines: List[str], base_indent: int) -> Any:
        if not lines:
            return {}

        first_line = lines[0]
        first_stripped = first_line.lstrip(" ")
        is_list = first_stripped.startswith("- ")

        if is_list:
            result_list = []
            i = 0
            while i < len(lines):
                line = lines[i]
                curr_indent = _count_indent(line)
                stripped = line.lstrip(" ")

                if not stripped.startswith("- "):
                    i += 1
                    continue

                item_str = stripped[2:].strip()
                item_indent = curr_indent + 2

                # Collect sublines belonging to this item
                sublines = []
                j = i + 1
                while j < len(lines):
                    next_indent = _count_indent(lines[j])
                    if next_indent < item_indent and lines[j].lstrip(" ").startswith("- "):
                        break
                    if next_indent < curr_indent:
                        break
                    sublines.append(lines[j])
                    j += 1

                if sublines:
                    if item_str:
                        # item_str might be a key like "key:" or a scalar
                        if _split_key(item_str):
                            k, v = _split_key(item_str)
                            block = parse_block(sublines, item_indent)
                            if isinstance(block, dict):
                                val_dict = {k.strip(): _parse_scalar(v) if v.strip() else block}
                                if v.strip():
                                    val_dict.update(block)
                                result_list.append(val_dict)
                            else:
                                result_list.append({k.strip(): block})
                        else:
                            result_list.append(_parse_scalar(item_str))
                    else:
                        result_list.append(parse_block(sublines, item_indent))
                else:
                    if _split_key(item_str) and not (item_str.startswith("{") and item_str.endswith("}")):
                        k, v = _split_key(item_str)
                        result_list.append({k.strip(): _parse_scalar(v.strip())})
                    else:
                        result_list.append(_parse_scalar(item_str))
                i = j
            return result_list

        else:
            result_dict = {}
            i = 0
            while i < len(lines):
                line = lines[i]
                curr_indent = _count_indent(line)
                stripped = line.lstrip(" ")

                if not _split_key(stripped):
                    i += 1
                    continue

                key, val_part = _split_key(stripped)
                key = key.strip().strip('"').strip("'")
                val_part = val_part.strip()

                sublines = []
                j = i + 1
                while j < len(lines):
                    next_indent = _count_indent(lines[j])
                    if next_indent <= curr_indent:
                        break
                    sublines.append(lines[j])
                    j += 1

                if sublines:
                    child_indent = _count_indent(sublines[0])
                    parsed_sub = parse_block(sublines, child_indent)
                    if val_part:
                        # Has inline value plus sub-block
                        scalar = _parse_scalar(val_part)
                        result_dict[key] = scalar
                    else:
                        result_dict[key] = parsed_sub
                else:
                    result_dict[key] = _parse_scalar(val_part)

                i = j
            return result_dict

    first_indent = _count_indent(clean_lines[0])
    return parse_block(clean_lines, first_indent)

def load(stream: Any) -> Any:
    return safe_load(stream)

def dump(data: Any, sort_keys: bool = False, indent: int = 2) -> str:
    """Serialize Python native data structure into clean YAML string."""
    def _dump_obj(obj: Any, level: int) -> List[str]:
        sp = " " * (level * indent)
        lines = []

        if isinstance(obj, dict):
            keys = sorted(obj.keys()) if sort_keys else list(obj.keys())
            for k in keys:
                v = obj[k]
                if isinstance(v, (dict, list)):
                    if not v:
                        lines.append(f"{sp}{k}: {json.dumps(v)}")
                    else:
                        lines.append(f"{sp}{k}:")
                        lines.extend(_dump_obj(v, level + 1))
                elif isinstance(v, str):
                    if "\n" in v:
                        lines.append(f"{sp}{k}: |")
                        for sub in v.splitlines():
                            lines.append(f"{sp}{' ' * indent}{sub}")
                    elif ":" in v or "#" in v or v == "" or v.startswith(("@", "`")):
                        lines.append(f"{sp}{k}: \"{v}\"")
                    else:
                        lines.append(f"{sp}{k}: {v}")
                elif v is None:
                    lines.append(f"{sp}{k}: null")
                elif isinstance(v, bool):
                    lines.append(f"{sp}{k}: {'true' if v else 'false'}")
                else:
                    lines.append(f"{sp}{k}: {v}")

        elif isinstance(obj, list):
            for item in obj:
                if isinstance(item, dict):
                    if not item:
                        lines.append(f"{sp}- {{}}")
                    else:
                        # First key on same line as hyphen
                        keys = sorted(item.keys()) if sort_keys else list(item.keys())
                        first_k = keys[0]
                        first_v = item[first_k]
                        if isinstance(first_v, (dict, list)):
                            lines.append(f"{sp}- {first_k}:")
                            lines.extend(_dump_obj(first_v, level + 2))
                        else:
                            val_str = f"\"{first_v}\"" if isinstance(first_v, str) and (":" in first_v or not first_v) else (json.dumps(first_v) if isinstance(first_v, bool) or first_v is None else str(first_v))
                            lines.append(f"{sp}- {first_k}: {val_str}")

                        for remaining_k in keys[1:]:
                            rem_v = item[remaining_k]
                            if isinstance(rem_v, (dict, list)):
                                lines.append(f"{sp}  {remaining_k}:")
                                lines.extend(_dump_obj(rem_v, level + 2))
                            else:
                                val_str = f"\"{rem_v}\"" if isinstance(rem_v, str) and (":" in rem_v or not rem_v) else (json.dumps(rem_v) if isinstance(rem_v, bool) or rem_v is None else str(rem_v))
                                lines.append(f"{sp}  {remaining_k}: {val_str}")
                elif isinstance(item, list):
                    lines.append(f"{sp}-")
                    lines.extend(_dump_obj(item, level + 1))
                else:
                    val_str = f"\"{item}\"" if isinstance(item, str) and (":" in item or not item) else (json.dumps(item) if isinstance(item, bool) or item is None else str(item))
                    lines.append(f"{sp}- {val_str}")

        else:
            lines.append(f"{sp}{obj}")

        return lines

    result_lines = _dump_obj(data, 0)
    return "\n".join(result_lines) + "\n"
