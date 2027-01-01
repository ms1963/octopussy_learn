from dataclasses import dataclass, field
from typing import Dict, List, Optional
import os
import json

try:
    import yaml
except ImportError:
    from octopussy.utils import yaml

@dataclass
class LLMConfig:
    provider: str = "openrouter"
    model: str = "openai/gpt-5.4-mini"
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    fallback_models: List[str] = field(default_factory=lambda: ["ollama/llama3.1:8b", "openrouter/anthropic/claude-sonnet-5.6"])
    max_tokens: int = 4096
    temperature: float = 0.7

@dataclass
class SecurityConfig:
    secret_key: str = "octopussy-default-secret-key-change-in-prod"
    token_budget_default: int = 100_000
    token_budget_global: int = 1_000_000
    allowed_domains: List[str] = field(default_factory=lambda: ["software_engineering", "general", "diagnostics"])
    enable_guardrails: bool = True

@dataclass
class AppConfig:
    name: str = "Octopussy"
    env: str = "production"
    log_level: str = "INFO"
    data_dir: str = "data"
    llm: LLMConfig = field(default_factory=LLMConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    subagent_limit: int = 8
    default_language: str = "en"

    @classmethod
    def load(cls, path: Optional[str] = None) -> "AppConfig":
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
                data = yaml.safe_load(content) or {}
                llm_data = data.get("llm", {})
                sec_data = data.get("security", {})
                return cls(
                    name=data.get("name", "Octopussy"),
                    env=data.get("env", "production"),
                    log_level=data.get("log_level", "INFO"),
                    data_dir=data.get("data_dir", "data"),
                    subagent_limit=data.get("subagent_limit", 8),
                    default_language=data.get("default_language", "en"),
                    llm=LLMConfig(**llm_data) if llm_data else LLMConfig(),
                    security=SecurityConfig(**sec_data) if sec_data else SecurityConfig(),
                )
        return cls()
