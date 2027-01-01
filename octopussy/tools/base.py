from dataclasses import dataclass, field
from typing import Callable, Dict, Any, Optional

from octopussy.tools.schema import normalize_input_schema, schema_from_function

# Risk levels used by the harness policy (octopussy.security.harness).
RISK_LEVELS = ("safe", "moderate", "dangerous")


@dataclass
class ToolParameter:
    name: str
    type: str
    description: str
    required: bool = True


@dataclass
class ToolDefinition:
    """
    A tool as Octopussy and MCP (2026-07-28) see it.

    ``parameters`` holds the JSON Schema of the input (an object schema). The
    legacy property map of Octopussy 1.x is still accepted and normalized by
    ``input_schema``.
    """
    name: str
    description: str
    parameters: Dict[str, Any]
    func: Callable[..., Any]
    title: Optional[str] = None
    risk: str = "moderate"
    annotations: Dict[str, Any] = field(default_factory=dict)
    output_schema: Optional[Dict[str, Any]] = None
    untrusted_output: bool = False   # output may contain third-party text (web, MCP, files)
    source: str = "builtin"          # builtin | python | polyglot:<dir> | mcp:<server>

    def __post_init__(self):
        if self.risk not in RISK_LEVELS:
            raise ValueError(f"risk must be one of {RISK_LEVELS}, got {self.risk!r}")

    @property
    def input_schema(self) -> Dict[str, Any]:
        return normalize_input_schema(self.parameters)

    def to_mcp(self) -> Dict[str, Any]:
        """Tool object as returned by MCP ``tools/list``."""
        entry: Dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }
        if self.title:
            entry["title"] = self.title
        annotations = dict(self.annotations)
        if self.risk == "safe":
            annotations.setdefault("readOnlyHint", True)
        if self.risk == "dangerous":
            annotations.setdefault("destructiveHint", True)
        if self.untrusted_output:
            annotations.setdefault("openWorldHint", True)
        if annotations:
            entry["annotations"] = annotations
        if self.output_schema:
            entry["outputSchema"] = self.output_schema
        return entry


def tool(
    name: Optional[str] = None,
    description: Optional[str] = None,
    risk: str = "moderate",
    params: Optional[Dict[str, str]] = None,
    title: Optional[str] = None,
    annotations: Optional[Dict[str, Any]] = None,
    untrusted_output: bool = False,
):
    """
    Decorator that turns a Python function into an Octopussy / MCP tool.

    The input schema comes from the type hints; parameter descriptions come
    from ``params`` or from a Google-style ``Args:`` section of the docstring.
    """
    def decorator(fn: Callable[..., Any]):
        t_name = name or fn.__name__
        t_desc = description or (fn.__doc__ or "").strip().split("\n\n")[0]
        fn._tool_def = ToolDefinition(
            name=t_name,
            description=t_desc,
            parameters=schema_from_function(fn, params),
            func=fn,
            title=title,
            risk=risk,
            annotations=dict(annotations or {}),
            untrusted_output=untrusted_output,
            source="python",
        )
        return fn
    return decorator


class BaseTool:
    """Base class for class-based tool implementations."""
    name: str = ""
    description: str = ""

    def __init__(self, name: Optional[str] = None, description: Optional[str] = None):
        if name:
            self.name = name
        if description:
            self.description = description

    def execute(self, *args, **kwargs) -> Any:
        raise NotImplementedError("Subclasses must implement execute")

    def __call__(self, *args, **kwargs) -> Any:
        return self.execute(*args, **kwargs)
