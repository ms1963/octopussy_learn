"""
LLM Generation as a First-Class Tool in Octopussy.

Allows agents to invoke nested LLM reasoning or prompt completion as a standard tool call.
"""

from typing import Optional
from octopussy.tools.base import tool
from octopussy.llm.base import BaseLLMProvider, Message
from octopussy.llm.failover import FailoverLLMProvider

_active_llm_provider: Optional[BaseLLMProvider] = None

def set_active_llm_provider(provider: Optional[BaseLLMProvider]):
    """Set the globally available LLM provider for the llm_generate tool."""
    global _active_llm_provider
    _active_llm_provider = provider

def get_active_llm_provider() -> Optional[BaseLLMProvider]:
    """Retrieve the globally active LLM provider."""
    return _active_llm_provider

@tool(
    name="llm_generate",
    description=("Send a separate prompt to the configured LLM provider (a nested call, slow). "
                 "Only for delegating an isolated sub-task; an agent writes ordinary text itself. "
                 "Hidden from ReACT agents unless allowed_tools names it."),
    params={"prompt": "User prompt", "system_prompt": "Optional system prompt", "max_tokens": "Maximum tokens to generate"},
)
def llm_generate(prompt: str, system_prompt: Optional[str] = None, max_tokens: int = 1024) -> str:
    """Execute LLM generation via configured provider."""
    global _active_llm_provider
    if _active_llm_provider is None:
        return (
            "LLM Provider not configured. Configure via environment variables "
            "(OPENROUTER_API_KEY or OLLAMA_BASE_URL) or call set_active_llm_provider()."
        )
    messages = []
    if system_prompt:
        messages.append(Message(role="system", content=system_prompt))
    messages.append(Message(role="user", content=prompt))
    try:
        response = _active_llm_provider.generate(messages, max_tokens=max_tokens)
        return response.content
    except Exception as e:
        return f"LLM Generation Error: {str(e)}"
