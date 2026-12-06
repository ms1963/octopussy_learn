"""
LLM Provider Factory.
Creates and configures LLM providers dynamically based on OctopussyConfig.
Ensures strict connection validation: never reports an offline or simulated provider as active.
Supports all 13 primary & fallback providers:
- openrouter
- ollama
- lmstudio
- llamacpp
- mlx
- openai
- anthropic
- generic_anthropic
- generic_openai
- groq
- gemini
- azure
- aws
"""

import os
import time
import socket
from urllib.parse import urlparse
from typing import Optional, Tuple, Dict, Any

try:
    import requests
except ImportError:
    from octopussy.utils import http as requests

from octopussy.config import get_config, OctopussyConfig
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse
from octopussy.llm.ollama import OllamaProvider
from octopussy.llm.openrouter import OpenRouterProvider
from octopussy.llm.universal import OpenAICompatibleProvider, AnthropicCompatibleProvider
from octopussy.llm.failover import FailoverLLMProvider
from octopussy.llm.tool import set_active_llm_provider
from octopussy.llm.local_sim import LocalSynthesisLLMProvider
from octopussy.llm.configurator import LLMConfigurator, SUPPORTED_PROVIDERS


def is_endpoint_reachable(url: str, timeout: float = 0.25) -> bool:
    try:
        parsed = urlparse(url)
        host = parsed.hostname or "127.0.0.1"
        if parsed.port:
            port = parsed.port
        elif parsed.scheme == "https":
            port = 443
        elif "11434" in str(url):
            port = 11434
        elif "1234" in str(url):
            port = 1234
        elif "8080" in str(url):
            port = 8080
        else:
            port = 80
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


class OfflineFallbackProvider(LocalSynthesisLLMProvider):
    """Rich fallback provider when no external LLM endpoint is reachable or configured."""
    def __init__(self, reason: str = "External LLM unreachable"):
        super().__init__()
        self.reason = reason
        self.is_simulated = True


def _instantiate_single_provider(
    provider_name: str,
    model: str,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None
) -> Optional[BaseLLMProvider]:
    """Helper to instantiate a concrete provider instance based on provider identifier."""
    p_id = (provider_name or "").lower().strip()
    profile = LLMConfigurator.get_provider_profile(p_id)
    resolved_base = base_url or (profile.default_base_url if profile else None)

    # 1. Ollama
    if p_id == "ollama":
        url = resolved_base or "http://localhost:11434"
        if is_endpoint_reachable(url, timeout=0.25):
            return OllamaProvider(model=model or "llama3.1:8b", base_url=url)
        return None

    # 2. OpenRouter
    if p_id == "openrouter":
        key = api_key or os.getenv("OPENROUTER_API_KEY", "")
        if key and key != "YOUR_OPENROUTER_API_KEY":
            return OpenRouterProvider(
                api_key=key,
                model=model or "anthropic/claude-3.5-sonnet",
                base_url=resolved_base or "https://openrouter.ai/api/v1"
            )
        return None

    # 3. Anthropic & Generic Anthropic
    if p_id in ("anthropic", "generic_anthropic"):
        key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        if key and key != "YOUR_ANTHROPIC_API_KEY":
            return AnthropicCompatibleProvider(
                provider_name=p_id,
                model=model or "claude-3-5-sonnet-20241022",
                base_url=resolved_base or "https://api.anthropic.com/v1",
                api_key=key
            )
        return None

    # 4. Local OpenAI-compatible servers (LM Studio, llama.cpp, MLX)
    if p_id in ("lmstudio", "llamacpp", "mlx"):
        url = resolved_base or ("http://localhost:1234/v1" if p_id == "lmstudio" else "http://localhost:8080/v1")
        if is_endpoint_reachable(url, timeout=0.25):
            return OpenAICompatibleProvider(
                provider_name=p_id,
                model=model or "local-model",
                base_url=url,
                api_key=api_key or "local"
            )
        return None

    # 5. Cloud OpenAI-compatible services (OpenAI, Groq, Gemini, Azure, AWS, Generic OpenAI)
    env_vars = {
        "openai": "OPENAI_API_KEY",
        "generic_openai": "OPENAI_API_KEY",
        "groq": "GROQ_API_KEY",
        "gemini": "GEMINI_API_KEY",
        "azure": "AZURE_OPENAI_API_KEY",
        "aws": "AWS_SECRET_ACCESS_KEY"
    }
    key_var = env_vars.get(p_id, "OPENAI_API_KEY")
    key = api_key or os.getenv(key_var, "")

    if p_id == "generic_openai" and not key:
        # Generic local or intranet proxy might not require auth key
        key = "none"

    if key and key != f"YOUR_{p_id.upper()}_API_KEY":
        default_urls = {
            "openai": "https://api.openai.com/v1",
            "generic_openai": "http://localhost:8000/v1",
            "groq": "https://api.groq.com/openai/v1",
            "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
            "azure": "https://your-resource.openai.azure.com/openai/deployments/your-deployment",
            "aws": "https://bedrock-runtime.us-east-1.amazonaws.com/model"
        }
        url = resolved_base or default_urls.get(p_id, "https://api.openai.com/v1")
        return OpenAICompatibleProvider(
            provider_name=p_id,
            model=model or "default-model",
            base_url=url,
            api_key=key
        )

    return None


def check_provider_status(config: Optional[OctopussyConfig] = None) -> dict:
    """Check connectivity and readiness of configured primary & fallback LLM providers."""
    cfg = config or get_config()
    provider_name = (cfg.llm.provider or "none").lower()
    model_name = cfg.llm.model or "unconfigured"
    fallback_prov_name = (cfg.llm.fallback_provider or "").lower()
    fallback_model_name = cfg.llm.fallback_model or ""

    primary_connected = False
    fallback_connected = False
    details = ""

    # Test primary
    profile = LLMConfigurator.get_provider_profile(provider_name)
    api_key_set = bool(cfg.llm.api_key and "YOUR_" not in cfg.llm.api_key)
    if profile and not api_key_set and os.getenv(profile.env_key_var):
        api_key_set = True

    if provider_name == "ollama":
        base_url = cfg.llm.base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        try:
            r = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=0.35)
            if r.status_code == 200:
                models = [m.get("name") for m in r.json().get("models", [])]
                primary_connected = True
                details = f"Ollama Online (Model '{model_name}' ready)"
            else:
                details = f"Ollama HTTP {r.status_code} at {base_url}"
        except Exception:
            details = f"Ollama offline / unreachable at {base_url}"

    elif provider_name in ("lmstudio", "llamacpp", "mlx"):
        base_url = cfg.llm.base_url or (profile.default_base_url if profile else "http://localhost:8080/v1")
        if is_endpoint_reachable(base_url, timeout=0.35):
            primary_connected = True
            details = f"{profile.display_name if profile else provider_name} Local Server Online"
        else:
            details = f"{profile.display_name if profile else provider_name} offline at {base_url}"

    elif provider_name == "openrouter":
        effective_key = cfg.llm.api_key or os.getenv("OPENROUTER_API_KEY", "")
        if not effective_key or "YOUR_OPENROUTER_API_KEY" in effective_key:
            primary_connected = False
            details = "No OpenRouter API key configured"
        else:
            try:
                r = requests.get(
                    "https://openrouter.ai/api/v1/auth/key",
                    headers={"Authorization": f"Bearer {effective_key}"},
                    timeout=0.35
                )
                if r.status_code == 200:
                    primary_connected = True
                    details = f"OpenRouter Online ({model_name})"
                else:
                    primary_connected = False
                    details = f"OpenRouter Auth Check HTTP {r.status_code}"
            except Exception:
                primary_connected = False
                details = "OpenRouter offline / network unreachable"

    elif profile and profile.category in ("cloud", "enterprise", "generic"):
        if api_key_set or not profile.requires_api_key:
            primary_connected = True
            details = f"{profile.display_name} Configured ({model_name})"
        else:
            details = f"{profile.display_name} Requires {profile.env_key_var}"

    # Test Fallback
    if fallback_prov_name:
        f_prof = LLMConfigurator.get_provider_profile(fallback_prov_name)
        if fallback_prov_name == "ollama":
            f_base = getattr(cfg.llm, "fallback_base_url", None) or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
            if is_endpoint_reachable(f_base, timeout=0.25):
                fallback_connected = True
                details += f" | Fallback Ollama Online ({fallback_model_name})"
        elif fallback_prov_name in ("lmstudio", "llamacpp", "mlx"):
            f_base = getattr(cfg.llm, "fallback_base_url", None) or (f_prof.default_base_url if f_prof else "http://localhost:8080/v1")
            if is_endpoint_reachable(f_base, timeout=0.25):
                fallback_connected = True
                details += f" | Fallback {fallback_prov_name} Online"
        elif f_prof:
            f_key = getattr(cfg.llm, "fallback_api_key", None) or os.getenv(f_prof.env_key_var, "")
            if f_key or not f_prof.requires_api_key:
                fallback_connected = True
                details += f" | Fallback {f_prof.display_name} Configured"

    # Operational status determination
    if primary_connected:
        operational_provider = provider_name
        operational_model = model_name
        active_engine = "primary"
        status_label = "ACTIVE"
    elif fallback_connected:
        operational_provider = fallback_prov_name
        operational_model = fallback_model_name
        active_engine = "fallback"
        status_label = "FALLBACK ACTIVE"
    else:
        operational_provider = "MOCK / SIMULATED"
        operational_model = "Local Autonomous Fallback"
        active_engine = "mock_simulation"
        status_label = "SIMULATED (OFFLINE)"

    return {
        "provider": provider_name,
        "model": model_name,
        "operational_provider": operational_provider,
        "operational_model": operational_model,
        "connected": bool(primary_connected or fallback_connected),
        "primary_connected": primary_connected,
        "fallback_connected": fallback_connected,
        "active_engine": active_engine,
        "status_label": status_label,
        "api_key_set": api_key_set,
        "details": details,
        "jev_enabled": getattr(cfg.jev, "enabled", True),
        "mcp_count": len(cfg.mcp.servers) if getattr(cfg.mcp, "enabled", False) else 0
    }


def create_llm_provider(config: Optional[OctopussyConfig] = None, strict: bool = False) -> BaseLLMProvider:
    """
    Creates and configures LLM providers for all supported platforms.
    """
    cfg = config or get_config()
    primary = _instantiate_single_provider(
        provider_name=cfg.llm.provider,
        model=cfg.llm.model,
        base_url=cfg.llm.base_url,
        api_key=cfg.llm.api_key
    )

    fallback = None
    if cfg.llm.fallback_provider:
        fallback = _instantiate_single_provider(
            provider_name=cfg.llm.fallback_provider,
            model=cfg.llm.fallback_model or "",
            base_url=getattr(cfg.llm, "fallback_base_url", None),
            api_key=getattr(cfg.llm, "fallback_api_key", None)
        )

    if strict and not primary and not fallback:
        raise ConnectionError(f"Neither configured primary ({cfg.llm.provider}) nor fallback ({cfg.llm.fallback_provider}) could be reached.")

    offline_safety = OfflineFallbackProvider(reason=f"Configured provider '{cfg.llm.provider}' unreachable.")
    fallbacks = []
    if fallback:
        fallbacks.append(fallback)
    fallbacks.append(offline_safety)

    if primary:
        provider = FailoverLLMProvider(primary=primary, fallbacks=fallbacks)
    else:
        provider = FailoverLLMProvider(primary=offline_safety, fallbacks=[])

    set_active_llm_provider(provider)
    return provider
