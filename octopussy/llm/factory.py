"""
LLM Provider Factory.

Creates real LLM providers from OctopussyConfig. There is no simulator and no
silent offline fallback: if neither the primary nor the fallback provider can
be built, create_llm_provider() raises LLMNotConfiguredError, and every call
that fails at runtime surfaces the real error of the provider.

Supported providers (primary and fallback):
openrouter, ollama, lmstudio, llamacpp, mlx, openai, anthropic,
generic_anthropic, generic_openai, groq, gemini, azure, aws
"""

import logging
import os
import socket
from urllib.parse import urlparse
from typing import Optional, Tuple

try:
    import requests
except ImportError:
    from octopussy.utils import http as requests

from octopussy.config import get_config, OctopussyConfig
from octopussy.llm.base import BaseLLMProvider
from octopussy.llm.ollama import OllamaProvider
from octopussy.llm.openrouter import OpenRouterProvider
from octopussy.llm.universal import OpenAICompatibleProvider, AnthropicCompatibleProvider
from octopussy.llm.failover import FailoverLLMProvider
from octopussy.llm.tool import set_active_llm_provider
from octopussy.llm.configurator import LLMConfigurator

# Markers of unfilled template values. A URL or key containing one of them is not a configuration.
_PLACEHOLDERS = ("YOUR_", "YOUR-", "your-resource", "your-deployment", "my-custom-llm.corp.internal",
                 "my-anthropic-proxy.corp.internal")
_LOCAL_OPENAI = ("lmstudio", "llamacpp", "mlx")
_CLOUD_OPENAI_URLS = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "aws": "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1",
}
_STATUS_TIMEOUT = float(os.getenv("OCTO_LLM_STATUS_TIMEOUT", "0.8"))


class LLMNotConfiguredError(RuntimeError):
    """No usable LLM provider is configured. Octopussy never invents answers, so it stops here."""


# Providers contributed by plugins (plugins/*.py exporting `octopussy_providers`).
_CUSTOM_PROVIDERS: dict = {}


def register_provider(name: str, provider_cls) -> None:
    """Register a provider class under `name` (used for llm.provider / llm.fallback_provider)."""
    _CUSTOM_PROVIDERS[(name or "").lower().strip()] = provider_cls


def registered_providers() -> dict:
    return dict(_CUSTOM_PROVIDERS)


def _build_custom(provider_cls, model: str, base_url: Optional[str], api_key: Optional[str]):
    """Instantiate a plugin provider with the keyword arguments its constructor accepts."""
    import inspect
    offered = {"model": model, "base_url": base_url, "api_key": api_key}
    try:
        params = inspect.signature(provider_cls).parameters
    except (TypeError, ValueError):
        params = {}
    if any(p.kind == p.VAR_KEYWORD for p in params.values()):
        kwargs = offered
    else:
        kwargs = {k: v for k, v in offered.items() if k in params}
    return provider_cls(**kwargs)


def _is_placeholder(value: Optional[str]) -> bool:
    return bool(value) and any(p in value for p in _PLACEHOLDERS)


def is_endpoint_reachable(url: str, timeout: float = 0.25) -> bool:
    """TCP reachability of the host/port behind an URL."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _resolve_key(p_id: str, api_key: Optional[str]) -> str:
    if api_key and not _is_placeholder(api_key):
        return api_key
    profile = LLMConfigurator.get_provider_profile(p_id)
    env_key = os.getenv(profile.env_key_var, "") if profile else ""
    return "" if _is_placeholder(env_key) else env_key


def build_single_provider(
    provider_name: str,
    model: str,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
) -> Tuple[Optional[BaseLLMProvider], str]:
    """Build one real provider. Returns (provider, "") or (None, reason it cannot be built)."""
    p_id = (provider_name or "").lower().strip()
    if not p_id or p_id == "none":
        return None, "no provider configured"
    if p_id in _CUSTOM_PROVIDERS:
        try:
            return _build_custom(_CUSTOM_PROVIDERS[p_id], model, base_url, api_key), ""
        except Exception as e:
            return None, f"plugin provider '{p_id}' failed to start: {e}"
    profile = LLMConfigurator.get_provider_profile(p_id)
    if profile is None:
        return None, f"unknown provider '{provider_name}'"
    p_id = profile.id
    url = base_url if (base_url and not _is_placeholder(base_url)) else None
    key = _resolve_key(p_id, api_key)
    model = model or profile.default_model

    if p_id == "ollama":
        name = model[len("ollama/"):] if model.startswith("ollama/") else model
        return OllamaProvider(model=name, base_url=url or profile.default_base_url), ""

    if p_id in _LOCAL_OPENAI:
        return OpenAICompatibleProvider(p_id, model, url or profile.default_base_url, api_key=key), ""

    if p_id == "openrouter":
        if not key:
            return None, "OpenRouter needs OPENROUTER_API_KEY (or llm.api_key)"
        return OpenRouterProvider(api_key=key, model=model, base_url=url or profile.default_base_url), ""

    if p_id in ("anthropic", "generic_anthropic"):
        if p_id == "generic_anthropic" and not url:
            return None, "generic_anthropic needs an explicit base_url"
        if not key:
            return None, f"{profile.display_name} needs {profile.env_key_var} (or llm.api_key)"
        return AnthropicCompatibleProvider(p_id, model, url or profile.default_base_url, api_key=key), ""

    if p_id == "generic_openai":
        if not url:
            return None, "generic_openai needs an explicit base_url"
        return OpenAICompatibleProvider(p_id, model, url, api_key=key), ""

    if p_id == "azure":
        if not url:
            return None, "azure needs base_url https://<resource>.openai.azure.com/openai/deployments/<deployment>"
        if not key:
            return None, f"azure needs {profile.env_key_var} (or llm.api_key)"
        return OpenAICompatibleProvider(p_id, model, url, api_key=key), ""

    # openai, groq, gemini, aws (Bedrock OpenAI-compatible endpoint)
    if not key:
        return None, f"{profile.display_name} needs {profile.env_key_var} (or llm.api_key)"
    return OpenAICompatibleProvider(p_id, model, url or _CLOUD_OPENAI_URLS.get(p_id, profile.default_base_url),
                                    api_key=key), ""


def _instantiate_single_provider(provider_name: str, model: str, base_url: Optional[str] = None,
                                 api_key: Optional[str] = None) -> Optional[BaseLLMProvider]:
    """Backward-compatible helper: the provider or None."""
    return build_single_provider(provider_name, model, base_url, api_key)[0]


def _probe(provider: BaseLLMProvider, p_id: str, timeout: float) -> Tuple[bool, str]:
    """Real readiness check against the provider's API (no generation, no cost)."""
    try:
        if isinstance(provider, OllamaProvider):
            r = requests.get(f"{provider.base_url}/api/tags", timeout=timeout)
            if r.status_code != 200:
                return False, f"HTTP {r.status_code} from {provider.base_url}/api/tags"
            names = [m.get("name", "") for m in r.json().get("models", [])]
            if provider.model not in names and f"{provider.model}:latest" not in names:
                return False, f"Ollama online, but model '{provider.model}' is not pulled"
            return True, "online, model available"
        if isinstance(provider, OpenRouterProvider):
            r = requests.get(f"{provider.base_url.rstrip('/')}/auth/key",
                             headers={"Authorization": f"Bearer {provider.api_key}"}, timeout=timeout)
            return (r.status_code == 200), ("key accepted" if r.status_code == 200 else f"key check HTTP {r.status_code}")
        if isinstance(provider, AnthropicCompatibleProvider):
            r = requests.get(f"{provider.base_url}/models", timeout=timeout,
                             headers={"x-api-key": provider.api_key, "anthropic-version": provider.anthropic_version})
            return (r.status_code == 200), ("key accepted" if r.status_code == 200 else f"models HTTP {r.status_code}")
        if isinstance(provider, OpenAICompatibleProvider):
            if p_id in ("azure", "aws"):
                # Neither endpoint offers a cheap authenticated listing call: only reachability is checked.
                ok = is_endpoint_reachable(provider.base_url, timeout=timeout)
                return ok, ("endpoint reachable (key not verified)" if ok else f"{provider.base_url} unreachable")
            headers = {"Authorization": f"Bearer {provider.api_key}"} if provider.api_key else {}
            r = requests.get(f"{provider.base_url}/models", headers=headers, timeout=timeout)
            return (r.status_code == 200), ("online" if r.status_code == 200 else f"models HTTP {r.status_code}")
        return False, "unknown provider type"
    except Exception as e:
        return False, f"unreachable ({type(e).__name__})"


def check_provider_status(config: Optional[OctopussyConfig] = None) -> dict:
    """Check the configured primary and fallback providers against their real APIs."""
    cfg = config or get_config()
    provider_name = (cfg.llm.provider or "none").lower()
    model_name = cfg.llm.model or ""
    fb_name = (cfg.llm.fallback_provider or "").lower()
    fb_model = cfg.llm.fallback_model or ""

    def check(name, model, base_url, key):
        prov, reason = build_single_provider(name, model, base_url, key)
        if prov is None:
            return False, False, reason
        ok, detail = _probe(prov, (name or "").lower(), _STATUS_TIMEOUT)
        return True, ok, detail

    p_conf, p_ok, p_detail = check(provider_name, model_name, cfg.llm.base_url, cfg.llm.api_key)
    details = f"{provider_name}: {p_detail}"
    f_conf, f_ok = False, False
    if fb_name:
        f_conf, f_ok, f_detail = check(fb_name, fb_model, getattr(cfg.llm, "fallback_base_url", None),
                                       getattr(cfg.llm, "fallback_api_key", None))
        details += f" | fallback {fb_name}: {f_detail}"

    if p_ok:
        op, om, engine, label = provider_name, model_name, "primary", "ACTIVE"
    elif f_ok:
        op, om, engine, label = fb_name, fb_model, "fallback", "FALLBACK ACTIVE"
    elif p_conf or f_conf:
        op, om, engine, label = "none", "", "none", "OFFLINE"
    else:
        op, om, engine, label = "none", "", "none", "NOT CONFIGURED"

    return {
        "provider": provider_name,
        "model": model_name,
        "operational_provider": op,
        "operational_model": om,
        "connected": bool(p_ok or f_ok),
        "primary_connected": p_ok,
        "fallback_connected": f_ok,
        "active_engine": engine,
        "status_label": label,
        "api_key_set": bool(_resolve_key(provider_name, cfg.llm.api_key)),
        "details": details,
        "jev_enabled": getattr(cfg.jev, "enabled", True),
        "mcp_count": len(cfg.mcp.servers) if getattr(cfg.mcp, "enabled", False) else 0,
    }


def create_llm_provider(config: Optional[OctopussyConfig] = None, strict: bool = True) -> BaseLLMProvider:
    """
    Build the real provider chain: primary, then the configured fallback.
    Raises LLMNotConfiguredError when neither can be built. `strict` is kept for API
    compatibility; Octopussy no longer has a non-strict (simulated) mode.
    """
    cfg = config or get_config()
    # Plugins may define providers (octopussy_providers); load them before resolving names.
    try:
        from octopussy.runtime import load_plugins
        load_plugins(cfg)
    except Exception as e:                     # a broken plugin must not hide built-in providers
        logging.getLogger("octopussy.llm.factory").warning("Plugins not loaded: %s", e)
    primary, p_reason = build_single_provider(cfg.llm.provider, cfg.llm.model, cfg.llm.base_url, cfg.llm.api_key)
    fallback, f_reason = (None, "")
    extra = []
    if cfg.llm.fallback_provider:
        fb_url = getattr(cfg.llm, "fallback_base_url", None)
        fb_key = getattr(cfg.llm, "fallback_api_key", None)
        fallback, f_reason = build_single_provider(cfg.llm.fallback_provider, cfg.llm.fallback_model or "",
                                                   fb_url, fb_key)
        # llm.fallback_models: further models of the fallback provider, tried in order.
        for model in getattr(cfg.llm, "fallback_models", None) or []:
            if model and model != cfg.llm.fallback_model:
                prov, _ = build_single_provider(cfg.llm.fallback_provider, model, fb_url, fb_key)
                if prov is not None:
                    extra.append(prov)

    chain = [p for p in (primary, fallback) if p is not None] + extra
    if not chain:
        msg = f"No usable LLM provider. Primary '{cfg.llm.provider}': {p_reason}."
        if cfg.llm.fallback_provider:
            msg += f" Fallback '{cfg.llm.fallback_provider}': {f_reason}."
        msg += " Run `octopussy configure-llm` or set the provider's API key."
        raise LLMNotConfiguredError(msg)

    provider = wrap_with_resilience(chain, cfg)
    set_active_llm_provider(provider)
    return provider


def wrap_with_resilience(chain, cfg: Optional[OctopussyConfig] = None) -> FailoverLLMProvider:
    """
    Failover chain configured from the `resilience` section: one circuit breaker per
    provider, exponential backoff retries per provider and a shared rate limiter.
    """
    from octopussy.resilience.backoff import ExponentialBackoffRetry
    from octopussy.resilience.rate_limiter import SlidingWindowRateLimiter
    from octopussy.security.token_budget import TokenBudgetExceededError

    cfg = cfg or get_config()
    res = cfg.resilience
    retry = None
    if res.max_retries > 0:
        retry = ExponentialBackoffRetry(
            max_retries=res.max_retries, base_delay=res.base_delay, max_delay=res.max_delay,
            exponential_factor=res.exponential_factor, jitter=res.jitter,
            retry_on_names=res.retry_on,
            never_retry=(LLMNotConfiguredError, TokenBudgetExceededError, ValueError, TypeError,
                         NotImplementedError))
    limiter = SlidingWindowRateLimiter(res.max_requests, res.window_seconds) if res.max_requests > 0 else None
    chain = list(chain)
    return FailoverLLMProvider(primary=chain[0], fallbacks=chain[1:],
                               failure_threshold=res.failure_threshold, recovery_time=res.recovery_time,
                               retry=retry, rate_limiter=limiter,
                               defaults={"temperature": cfg.llm.temperature, "max_tokens": cfg.llm.max_tokens})
