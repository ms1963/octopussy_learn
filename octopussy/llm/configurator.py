"""
Octopussy LLM Configurator Module.
Provides registry, schema definition, interactive CLI, and serialization for:
- OpenROUTER
- Ollama
- LMStudio
- llama.cpp
- MLX
- OpenAI
- Anthropic
- Generic Anthropic (custom base_url)
- Generic OpenAI (custom base_url)
- Groq
- Google Gemini
- Microsoft Azure OpenAI
- Amazon AWS Bedrock
"""

import os
import json
from dataclasses import dataclass, asdict, field
from typing import Dict, Any, List, Optional, Tuple


@dataclass
class LLMProviderProfile:
    id: str
    display_name: str
    category: str  # "cloud", "local", "enterprise", "generic"
    default_base_url: str
    default_model: str
    suggested_models: List[str]
    env_key_var: str
    requires_api_key: bool
    api_family: str  # "openai", "anthropic", "ollama", "azure", "aws"
    description: str
    docs_url: str = ""


# Full catalog of supported LLM Providers
SUPPORTED_PROVIDERS: Dict[str, LLMProviderProfile] = {
    "openrouter": LLMProviderProfile(
        id="openrouter",
        display_name="OpenRouter",
        category="cloud",
        default_base_url="https://openrouter.ai/api/v1",
        default_model="anthropic/claude-3.5-sonnet",
        suggested_models=[
            "anthropic/claude-3.5-sonnet",
            "openai/gpt-4o-mini",
            "meta-llama/llama-3.3-70b-instruct",
            "google/gemini-2.0-flash-exp:free",
            "deepseek/deepseek-chat"
        ],
        env_key_var="OPENROUTER_API_KEY",
        requires_api_key=True,
        api_family="openai",
        description="Unified API gateway accessing 200+ models from Claude, OpenAI, Meta, DeepSeek with failover routing."
    ),
    "ollama": LLMProviderProfile(
        id="ollama",
        display_name="Ollama",
        category="local",
        default_base_url="http://localhost:11434",
        default_model="llama3.1:8b",
        suggested_models=[
            "llama3.1:8b",
            "mistral:7b",
            "qwen2.5-coder:7b",
            "phi3:medium",
            "deepseek-r1:8b"
        ],
        env_key_var="OLLAMA_API_KEY",
        requires_api_key=False,
        api_family="ollama",
        description="Local inference engine for macOS, Linux, and Windows. Fully private and offline capable."
    ),
    "lmstudio": LLMProviderProfile(
        id="lmstudio",
        display_name="LM Studio",
        category="local",
        default_base_url="http://localhost:1234/v1",
        default_model="local-model",
        suggested_models=[
            "local-model",
            "meta-llama-3.1-8b-instruct",
            "mistral-7b-instruct-v0.3",
            "qwen2.5-7b-instruct"
        ],
        env_key_var="LMSTUDIO_API_KEY",
        requires_api_key=False,
        api_family="openai",
        description="Popular desktop local LLM runner exposing an OpenAI-compatible /v1 local server."
    ),
    "llamacpp": LLMProviderProfile(
        id="llamacpp",
        display_name="llama.cpp server",
        category="local",
        default_base_url="http://localhost:8080/v1",
        default_model="default",
        suggested_models=[
            "default",
            "llama-3-8b.Q4_K_M.gguf",
            "mistral-7b-instruct-v0.2.Q5_K_M.gguf"
        ],
        env_key_var="LLAMACPP_API_KEY",
        requires_api_key=False,
        api_family="openai",
        description="High-performance C/C++ GGUF inference server via llama-server with minimal memory footprint."
    ),
    "mlx": LLMProviderProfile(
        id="mlx",
        display_name="MLX (Apple Silicon)",
        category="local",
        default_base_url="http://localhost:8080/v1",
        default_model="mlx-community/Llama-3.2-3B-Instruct-4bit",
        suggested_models=[
            "mlx-community/Llama-3.2-3B-Instruct-4bit",
            "mlx-community/Qwen2.5-Coder-7B-Instruct-4bit",
            "mlx-community/Mistral-7B-Instruct-v0.3-4bit"
        ],
        env_key_var="MLX_API_KEY",
        requires_api_key=False,
        api_family="openai",
        description="Apple Silicon native framework optimized for unified memory and Apple GPU via mlx_lm.server."
    ),
    "openai": LLMProviderProfile(
        id="openai",
        display_name="OpenAI",
        category="cloud",
        default_base_url="https://api.openai.com/v1",
        default_model="gpt-4o",
        suggested_models=[
            "gpt-4o",
            "gpt-4o-mini",
            "o1",
            "o3-mini"
        ],
        env_key_var="OPENAI_API_KEY",
        requires_api_key=True,
        api_family="openai",
        description="Official OpenAI API for GPT-4o, GPT-4o-mini, and O-series reasoning models."
    ),
    "anthropic": LLMProviderProfile(
        id="anthropic",
        display_name="Anthropic",
        category="cloud",
        default_base_url="https://api.anthropic.com/v1",
        default_model="claude-3-5-sonnet-20241022",
        suggested_models=[
            "claude-3-5-sonnet-20241022",
            "claude-3-5-haiku-20241022",
            "claude-3-opus-20240229"
        ],
        env_key_var="ANTHROPIC_API_KEY",
        requires_api_key=True,
        api_family="anthropic",
        description="Official Anthropic Claude API for state-of-the-art reasoning, code, and agentic workflows."
    ),
    "generic_anthropic": LLMProviderProfile(
        id="generic_anthropic",
        display_name="Generic Anthropic (Custom URL)",
        category="generic",
        default_base_url="https://my-anthropic-proxy.corp.internal/v1",
        default_model="claude-3-5-sonnet",
        suggested_models=[
            "claude-3-5-sonnet",
            "claude-3-5-haiku",
            "custom-anthropic-model"
        ],
        env_key_var="ANTHROPIC_API_KEY",
        requires_api_key=True,
        api_family="anthropic",
        description="Custom enterprise gateway or reverse proxy implementing Anthropic Messages API format."
    ),
    "generic_openai": LLMProviderProfile(
        id="generic_openai",
        display_name="Generic OpenAI (Custom URL)",
        category="generic",
        default_base_url="https://my-custom-llm.corp.internal/v1",
        default_model="custom-model",
        suggested_models=[
            "custom-model",
            "corporate-llm-v1",
            "mistral-large-latest"
        ],
        env_key_var="OPENAI_API_KEY",
        requires_api_key=False,
        api_family="openai",
        description="Any custom corporate proxy, vLLM, TGI, or gateway exposing OpenAI /chat/completions format."
    ),
    "groq": LLMProviderProfile(
        id="groq",
        display_name="Groq (LPU)",
        category="cloud",
        default_base_url="https://api.groq.com/openai/v1",
        default_model="llama-3.3-70b-versatile",
        suggested_models=[
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
            "mixtral-8x7b-32768",
            "deepseek-r1-distill-llama-70b"
        ],
        env_key_var="GROQ_API_KEY",
        requires_api_key=True,
        api_family="openai",
        description="Ultra-fast LPU inference engine with low-latency streaming for open-weight models."
    ),
    "gemini": LLMProviderProfile(
        id="gemini",
        display_name="Google Gemini",
        category="cloud",
        default_base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        default_model="gemini-1.5-flash",
        suggested_models=[
            "gemini-1.5-flash",
            "gemini-1.5-pro",
            "gemini-2.0-flash-exp"
        ],
        env_key_var="GEMINI_API_KEY",
        requires_api_key=True,
        api_family="openai",
        description="Google Gemini multimodal LLMs via Google's OpenAI-compatible v1beta API endpoint."
    ),
    "azure": LLMProviderProfile(
        id="azure",
        display_name="Microsoft Azure OpenAI",
        category="enterprise",
        default_base_url="https://YOUR-RESOURCE.openai.azure.com/openai/deployments/YOUR-DEPLOYMENT",
        default_model="gpt-4o",
        suggested_models=[
            "gpt-4o",
            "gpt-4o-mini",
            "gpt-35-turbo"
        ],
        env_key_var="AZURE_OPENAI_API_KEY",
        requires_api_key=True,
        api_family="azure",
        description="Enterprise Microsoft Azure OpenAI Service with strict SLA, compliance, and private VNet."
    ),
    "aws": LLMProviderProfile(
        id="aws",
        display_name="Amazon AWS Bedrock (OpenAI-compatible endpoint)",
        category="enterprise",
        default_base_url="https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1",
        default_model="openai.gpt-oss-120b-1:0",
        suggested_models=[
            "openai.gpt-oss-120b-1:0",
            "openai.gpt-oss-20b-1:0"
        ],
        env_key_var="AWS_BEARER_TOKEN_BEDROCK",
        requires_api_key=True,
        api_family="openai",
        description="Amazon Bedrock Chat Completions endpoint (bedrock-runtime.<region>.amazonaws.com/openai/v1) "
                    "authenticated with an Amazon Bedrock API key (Bearer token)."
    )
}


class LLMConfigurator:
    """Configurator generator and validator for Octopussy LLM setup."""

    @staticmethod
    def list_providers() -> List[Dict[str, Any]]:
        """Return serialized list of all supported provider profiles."""
        return [asdict(p) for p in SUPPORTED_PROVIDERS.values()]

    @staticmethod
    def get_provider_profile(provider_id: str) -> Optional[LLMProviderProfile]:
        """Lookup provider profile by ID (case-insensitive, alias-friendly)."""
        clean_id = provider_id.strip().lower().replace(" ", "_").replace("-", "_").replace(".", "")
        aliases = {
            "openrouter": "openrouter",
            "ollama": "ollama",
            "lmstudio": "lmstudio",
            "lm_studio": "lmstudio",
            "llamacpp": "llamacpp",
            "llama_cpp": "llamacpp",
            "mlx": "mlx",
            "openai": "openai",
            "anthropic": "anthropic",
            "generic_anthropic": "generic_anthropic",
            "generic_openai": "generic_openai",
            "groq": "groq",
            "google_gemini": "gemini",
            "google": "gemini",
            "gemini": "gemini",
            "microsoft_azure": "azure",
            "azure": "azure",
            "amazon_aws": "aws",
            "aws": "aws",
            "bedrock": "aws"
        }
        resolved = aliases.get(clean_id, clean_id)
        return SUPPORTED_PROVIDERS.get(resolved)

    @classmethod
    def build_config(
        cls,
        primary_provider: str,
        primary_model: Optional[str] = None,
        primary_base_url: Optional[str] = None,
        primary_api_key: Optional[str] = None,
        fallback_provider: Optional[str] = None,
        fallback_model: Optional[str] = None,
        fallback_base_url: Optional[str] = None,
        fallback_api_key: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        enable_jev: bool = True
    ) -> Dict[str, Any]:
        """Construct a complete, well-formed Octopussy configuration dictionary."""
        p_prof = cls.get_provider_profile(primary_provider)
        if not p_prof:
            raise ValueError(f"Unsupported primary provider: {primary_provider}. Choose from: {list(SUPPORTED_PROVIDERS.keys())}")

        p_base = primary_base_url or p_prof.default_base_url
        p_mod = primary_model or p_prof.default_model

        llm_dict: Dict[str, Any] = {
            "provider": p_prof.id,
            "model": p_mod,
            "base_url": p_base,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens)
        }
        if primary_api_key:
            llm_dict["api_key"] = primary_api_key

        if fallback_provider:
            f_prof = cls.get_provider_profile(fallback_provider)
            if not f_prof:
                raise ValueError(f"Unsupported fallback provider: {fallback_provider}")
            f_base = fallback_base_url or f_prof.default_base_url
            f_mod = fallback_model or f_prof.default_model
            llm_dict["fallback_provider"] = f_prof.id
            llm_dict["fallback_model"] = f_mod
            llm_dict["fallback_base_url"] = f_base
            if fallback_api_key:
                llm_dict["fallback_api_key"] = fallback_api_key

        config_obj: Dict[str, Any] = {
            "llm": llm_dict,
            "jev": {
                "enabled": bool(enable_jev),
                "mode": "system1",
                "confidence_threshold": 0.85,
                "temperature_scaling": 1.2,
                "calibration_window": 100,
                "fast_path_intents": ["calculation", "query_status", "wiki_search", "help"]
            },
            "mcp": {
                "enabled": True,
                "protocol_version": "2026-07-28",
                "servers": []
            },
            "plugins_dir": "plugins",
            "wiki_dir": "data/wiki",
            "log_level": "INFO"
        }
        return config_obj

    @classmethod
    def save_config(cls, config_dict: Dict[str, Any], filepath: str = "octopussy.json") -> str:
        """Write JSON configuration to destination filepath."""
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(config_dict, f, indent=2)
        return os.path.abspath(filepath)
