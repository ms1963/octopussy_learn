import inspect
from dataclasses import dataclass, field
from typing import Callable, Dict, Any, Optional

@dataclass
class ToolParameter:
    name: str
    type: str
    description: str
    required: bool = True

@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: Dict[str, Any]
    func: Callable[..., Any]

def tool(name: Optional[str] = None, description: Optional[str] = None):
    """Decorator to convert any Python function into an Octopussy / MCP tool."""
    def decorator(fn: Callable[..., Any]):
        t_name = name or fn.__name__
        t_desc = description or (fn.__doc__ or "").strip()
        sig = inspect.signature(fn)
        params = {}
        for p_name, param in sig.parameters.items():
            p_type = "string"
            if param.annotation == int:
                p_type = "integer"
            elif param.annotation == float:
                p_type = "number"
            elif param.annotation == bool:
                p_type = "boolean"
            elif param.annotation == dict:
                p_type = "object"
            elif param.annotation == list:
                p_type = "array"
            params[p_name] = {
                "type": p_type,
                "required": param.default == inspect.Parameter.empty
            }
        fn._tool_def = ToolDefinition(name=t_name, description=t_desc, parameters=params, func=fn)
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
