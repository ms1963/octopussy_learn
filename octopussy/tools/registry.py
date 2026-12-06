from typing import Dict, Any, List, Optional, Callable
from octopussy.tools.base import ToolDefinition

class ToolRegistry:
    """GoF Registry Pattern for fundamental & user-defined tools."""
    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}

    def register(self, tool_def_or_fn: Any):
        if hasattr(tool_def_or_fn, "_tool_def"):
            t_def = tool_def_or_fn._tool_def
            self._tools[t_def.name] = t_def
        elif isinstance(tool_def_or_fn, ToolDefinition):
            self._tools[tool_def_or_fn.name] = tool_def_or_fn
        else:
            raise ValueError("Expected function decorated with @tool or ToolDefinition instance")

    def get(self, name: str) -> Optional[ToolDefinition]:
        return self._tools.get(name)

    def list_tools(self) -> List[str]:
        return list(self._tools.keys())

    def invoke(self, name: str, *args, **kwargs) -> Any:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' not found in registry.")
        tool_def = self._tools[name]
        return tool_def.func(*args, **kwargs)

    def get_mcp_manifest(self) -> List[Dict[str, Any]]:
        manifest = []
        for name, t_def in self._tools.items():
            manifest.append({
                "name": name,
                "description": t_def.description,
                "inputSchema": {
                    "type": "object",
                    "properties": t_def.parameters,
                    "required": [k for k, v in t_def.parameters.items() if v.get("required", False)]
                }
            })
        return manifest

    # Convenience POSA pattern alias
    def execute(self, name: str, *args, **kwargs) -> Any:
        return self.invoke(name, *args, **kwargs)
