import json
import threading
from typing import Dict, Any, List, Optional

from octopussy.tools.base import ToolDefinition
from octopussy.tools.schema import validate_arguments, ToolArgumentError


class ToolRegistry:
    """GoF Registry Pattern for fundamental & user-defined tools."""

    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}
        self._lock = threading.RLock()

    def register(self, tool_def_or_fn: Any):
        if hasattr(tool_def_or_fn, "_tool_def"):
            t_def = tool_def_or_fn._tool_def
        elif isinstance(tool_def_or_fn, ToolDefinition):
            t_def = tool_def_or_fn
        else:
            raise ValueError("Expected function decorated with @tool or ToolDefinition instance")
        with self._lock:
            self._tools[t_def.name] = t_def
        return t_def

    def unregister(self, name: str) -> bool:
        with self._lock:
            return self._tools.pop(name, None) is not None

    def get(self, name: str) -> Optional[ToolDefinition]:
        return self._tools.get(name)

    def list_tools(self) -> List[str]:
        return list(self._tools.keys())

    def definitions(self) -> List[ToolDefinition]:
        """All tool definitions in deterministic (name) order."""
        with self._lock:
            return [self._tools[k] for k in sorted(self._tools)]

    def invoke(self, name: str, *args, **kwargs) -> Any:
        """Direct call without validation (trusted, programmatic use)."""
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' not found in registry.")
        return self._tools[name].func(*args, **kwargs)

    def call(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        """
        Call a tool with a named-argument object validated against its JSON
        Schema. This is the path for model-generated calls (ReACT, MCP).
        """
        t_def = self.get(name)
        if t_def is None:
            raise KeyError(f"Tool '{name}' not found. Available: {', '.join(sorted(self._tools))}")
        args = validate_arguments(arguments or {}, t_def.input_schema)
        return t_def.func(**args)

    def overlay(self, extra: Optional[List[ToolDefinition]] = None) -> "ToolRegistry":
        """New registry with all tools of this one plus ``extra`` (per-run tools)."""
        child = ToolRegistry()
        with self._lock:
            child._tools.update(self._tools)
        for t_def in extra or []:
            child.register(t_def)
        return child

    def get_mcp_manifest(self) -> List[Dict[str, Any]]:
        """Tool list for MCP ``tools/list`` (deterministic order, SHOULD per 2026-07-28)."""
        return [t.to_mcp() for t in self.definitions()]

    def describe_for_llm(self, names: Optional[List[str]] = None) -> str:
        """
        Tool catalogue for a model prompt: name, description and input schema
        per tool, in the same shape MCP ``tools/list`` returns.
        """
        items = [t.to_mcp() for t in self.definitions() if names is None or t.name in names]
        for item in items:
            item.pop("annotations", None)
        return json.dumps(items, ensure_ascii=False, indent=1)

    # Convenience POSA pattern alias
    def execute(self, name: str, *args, **kwargs) -> Any:
        return self.invoke(name, *args, **kwargs)


__all__ = ["ToolRegistry", "ToolArgumentError"]
