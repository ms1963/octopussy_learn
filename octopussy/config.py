import os
import json
import logging
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from octopussy.utils import yaml

logger = logging.getLogger("octopussy.config")


@dataclass
class LLMConfig:
    provider: str = "openrouter"
    model: str = "gpt-4o-mini"
    base_url: Optional[str] = "https://openrouter.ai/api/v1"
    api_key: Optional[str] = None
    fallback_provider: Optional[str] = "ollama"
    fallback_model: Optional[str] = "ollama/gemma4:12b"
    fallback_base_url: Optional[str] = "http://localhost:11434"
    temperature: float = 0.7
    max_tokens: int = 2048


@dataclass
class JevConfig:
    enabled: bool = True
    mode: str = "system1"
    confidence_threshold: float = 0.85
    temperature_scaling: float = 1.2
    calibration_window: int = 100
    fast_path_intents: List[str] = field(
        default_factory=lambda: ["calculation", "query_status", "wiki_search", "help"]
    )


@dataclass
class MCPServerConfig:
    name: str
    transport: str = "stdio"  # "stdio" or "http_sse"
    command: Optional[List[str]] = None
    url: Optional[str] = None
    protocol_version: str = "2026-07-28"
    env: Dict[str, str] = field(default_factory=dict)
    timeout: int = 30


@dataclass
class MCPConfig:
    enabled: bool = True
    protocol_version: str = "2026-07-28"
    servers: List[MCPServerConfig] = field(default_factory=list)


@dataclass
class OctopussyConfig:
    llm: LLMConfig = field(default_factory=LLMConfig)
    jev: JevConfig = field(default_factory=JevConfig)
    mcp: MCPConfig = field(default_factory=MCPConfig)
    plugins_dir: str = "plugins"
    wiki_dir: str = "data/wiki"
    log_level: str = "INFO"

    @classmethod
    def load(cls, config_path: Optional[str] = None) -> "OctopussyConfig":
        """Load configuration resolving file, env vars, and defaults."""
        path = config_path or os.getenv("OCTOPUSSY_CONFIG", "octopussy.json")
        data: Dict[str, Any] = {}

        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                try:
                    data = json.loads(content)
                except Exception:
                    data = yaml.safe_load(content) or {}
                logger.info(f"Loaded Octopussy configuration from {path}")
            except Exception as e:
                logger.warning(f"Could not parse {path}: {e}")

        # 1. Parse LLM section
        llm_data = data.get("llm", {})
        provider = os.getenv("OCTO_LLM_PROVIDER", llm_data.get("provider", "openrouter")).strip().lower()
        raw_base_url = os.getenv("OPENROUTER_BASE_URL", os.getenv("OLLAMA_BASE_URL", llm_data.get("base_url")))
        if provider == "openrouter":
            base_url = os.getenv("OPENROUTER_BASE_URL", llm_data.get("base_url", "https://openrouter.ai/api/v1"))
        elif provider == "ollama":
            base_url = os.getenv("OLLAMA_BASE_URL", llm_data.get("base_url", "http://localhost:11434"))
        else:
            base_url = raw_base_url

        model = os.getenv("OCTO_LLM_MODEL", llm_data.get("model", "gpt-4o-mini"))
        api_key = os.getenv("OPENROUTER_API_KEY", os.getenv("OCTO_LLM_API_KEY", llm_data.get("api_key")))
        fallback_provider = os.getenv("OCTO_FALLBACK_PROVIDER", llm_data.get("fallback_provider", "ollama"))
        fallback_model = os.getenv("OCTO_FALLBACK_MODEL", llm_data.get("fallback_model", "ollama/gemma4:12b"))
        fallback_base_url = os.getenv("OLLAMA_BASE_URL", llm_data.get("fallback_base_url", "http://localhost:11434"))
        temperature = float(os.getenv("OCTO_TEMPERATURE", llm_data.get("temperature", 0.7)))
        max_tokens = int(os.getenv("OCTO_MAX_TOKENS", llm_data.get("max_tokens", 2048)))

        llm_cfg = LLMConfig(
            provider=provider,
            model=model,
            base_url=base_url,
            api_key=api_key,
            fallback_provider=fallback_provider,
            fallback_model=fallback_model,
            fallback_base_url=fallback_base_url,
            temperature=temperature,
            max_tokens=max_tokens
        )

        # 2. Parse Jev section
        jev_data = data.get("jev", {})
        jev_enabled_env = os.getenv("OCTO_JEV_ENABLED")
        jev_enabled = (jev_enabled_env.lower() in ("true", "1", "yes")) if jev_enabled_env else jev_data.get("enabled", True)
        jev_mode = os.getenv("OCTO_JEV_MODE", jev_data.get("mode", "system1"))
        jev_thresh = float(os.getenv("OCTO_JEV_THRESHOLD", jev_data.get("confidence_threshold", 0.85)))
        jev_temp = float(os.getenv("OCTO_JEV_TEMP_SCALE", jev_data.get("temperature_scaling", 1.2)))
        jev_win = int(os.getenv("OCTO_JEV_CALIBRATION_WINDOW", jev_data.get("calibration_window", 100)))
        jev_intents = jev_data.get("fast_path_intents", ["calculation", "query_status", "wiki_search", "help"])

        jev_cfg = JevConfig(
            enabled=jev_enabled,
            mode=jev_mode,
            confidence_threshold=jev_thresh,
            temperature_scaling=jev_temp,
            calibration_window=jev_win,
            fast_path_intents=jev_intents
        )

        # 3. Parse MCP 2.0 section
        mcp_data = data.get("mcp", {})
        mcp_servers = []
        for s in mcp_data.get("servers", []):
            mcp_servers.append(MCPServerConfig(
                name=s.get("name", "unnamed_server"),
                transport=s.get("transport", "stdio"),
                command=s.get("command"),
                url=s.get("url"),
                protocol_version=s.get("protocol_version", "2026-07-28"),
                env=s.get("env", {}),
                timeout=s.get("timeout", 30)
            ))

        mcp_cfg = MCPConfig(
            enabled=mcp_data.get("enabled", True),
            protocol_version=mcp_data.get("protocol_version", "2026-07-28"),
            servers=mcp_servers
        )

        # Root fields
        plugins_dir = data.get("plugins_dir", "plugins")
        wiki_dir = data.get("wiki_dir", "data/wiki")
        log_level = os.getenv("OCTO_LOG_LEVEL", data.get("log_level", "INFO")).upper()

        return cls(
            llm=llm_cfg,
            jev=jev_cfg,
            mcp=mcp_cfg,
            plugins_dir=plugins_dir,
            wiki_dir=wiki_dir,
            log_level=log_level
        )

# Global configuration instance cache and getter
_global_config: Optional[OctopussyConfig] = None

def get_config(reload: bool = False, config_path: Optional[str] = None) -> OctopussyConfig:
    """Retrieve or initialize the singleton Octopussy configuration instance."""
    global _global_config
    if _global_config is None or reload or config_path:
        _global_config = OctopussyConfig.load(config_path=config_path)
    return _global_config

def set_config(cfg: OctopussyConfig) -> None:
    """Set the singleton Octopussy configuration instance."""
    global _global_config
    _global_config = cfg
