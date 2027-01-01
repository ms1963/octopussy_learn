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
    fallback_api_key: Optional[str] = None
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
    # Real Jev System-1 decision model, reached through the OpenRouter Decisions API
    # (POST {base_url}/decisions). The key is read from OCTO_JEV_API_KEY or the env var named here.
    base_url: str = "https://openrouter.ai/api/v1"
    model: str = "typesafe/jev-1.16"
    api_key_env: str = "OPENROUTER_API_KEY"
    timeout: float = 10.0


# Octopussy 2.0 speaks exactly one MCP version.
MCP_PROTOCOL_VERSION = "2026-07-28"
MCP_TRANSPORTS = ("stdio", "http")


def _mcp_transport(value: Optional[str]) -> str:
    t = (value or "stdio").strip().lower()
    if t in ("http_sse", "sse", "streamable_http", "streamable-http"):
        logger.warning("MCP transport '%s' is mapped to 'http' (Streamable HTTP, MCP %s).", t, MCP_PROTOCOL_VERSION)
        t = "http"
    if t not in MCP_TRANSPORTS:
        raise ValueError(f"Unknown MCP transport '{value}'. Use one of {MCP_TRANSPORTS}.")
    return t


def _mcp_version(value: Optional[str]) -> str:
    if value and value != MCP_PROTOCOL_VERSION:
        logger.warning("MCP protocol_version '%s' ignored: Octopussy only supports %s.", value, MCP_PROTOCOL_VERSION)
    return MCP_PROTOCOL_VERSION


@dataclass
class MCPServerConfig:
    name: str
    transport: str = "stdio"  # "stdio" or "http" (Streamable HTTP)
    command: Optional[List[str]] = None
    url: Optional[str] = None
    protocol_version: str = MCP_PROTOCOL_VERSION
    env: Dict[str, str] = field(default_factory=dict)
    timeout: int = 30
    auth_token_env: Optional[str] = None  # name of the env var holding the bearer token

    def __post_init__(self):
        self.transport = _mcp_transport(self.transport)
        self.protocol_version = _mcp_version(self.protocol_version)


@dataclass
class MCPConfig:
    enabled: bool = True
    protocol_version: str = MCP_PROTOCOL_VERSION
    servers: List[MCPServerConfig] = field(default_factory=list)

    def __post_init__(self):
        self.protocol_version = _mcp_version(self.protocol_version)


@dataclass
class HarnessConfig:
    """Guardrails are always on; these settings tune the tool policy."""
    max_risk: str = "moderate"          # tools above need approval
    deny_tools: List[str] = field(default_factory=list)
    max_tool_calls: int = 25
    max_output_chars: int = 20000


@dataclass
class LearningConfig:
    enabled: bool = True
    auto_approve: bool = False          # self-learned skills wait in quarantine
    allow_scripts: bool = False


@dataclass
class OctopussyConfig:
    llm: LLMConfig = field(default_factory=LLMConfig)
    jev: JevConfig = field(default_factory=JevConfig)
    mcp: MCPConfig = field(default_factory=MCPConfig)
    harness: HarnessConfig = field(default_factory=HarnessConfig)
    learning: LearningConfig = field(default_factory=LearningConfig)
    plugins_dir: str = "plugins"
    wiki_dir: str = "data/wiki"
    tools_dirs: List[str] = field(default_factory=lambda: ["tools"])
    skills_dirs: List[str] = field(default_factory=lambda: ["skills", "data/skills"])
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
        # The file's base_url belongs to the file's provider; when OCTO_LLM_PROVIDER selects
        # another provider it must not be reused (e.g. an OpenRouter URL for Ollama).
        file_provider = str(llm_data.get("provider", "openrouter")).strip().lower()
        file_base_url = llm_data.get("base_url") if file_provider == provider else None
        if provider == "openrouter":
            base_url = os.getenv("OPENROUTER_BASE_URL", file_base_url or "https://openrouter.ai/api/v1")
        elif provider == "ollama":
            base_url = os.getenv("OLLAMA_BASE_URL", file_base_url or "http://localhost:11434")
        else:
            base_url = file_base_url
        base_url = os.getenv("OCTO_LLM_BASE_URL", base_url)

        model = os.getenv("OCTO_LLM_MODEL", llm_data.get("model", "gpt-4o-mini"))
        # A provider-specific key (e.g. OPENROUTER_API_KEY) must never be sent to another vendor.
        api_key = os.getenv("OCTO_LLM_API_KEY", llm_data.get("api_key"))
        if provider == "openrouter" and os.getenv("OPENROUTER_API_KEY"):
            api_key = os.getenv("OPENROUTER_API_KEY")
        fallback_provider = os.getenv("OCTO_FALLBACK_PROVIDER", llm_data.get("fallback_provider", "ollama"))
        fallback_model = os.getenv("OCTO_FALLBACK_MODEL", llm_data.get("fallback_model", "ollama/gemma4:12b"))
        fallback_base_url = llm_data.get("fallback_base_url", "http://localhost:11434")
        if (fallback_provider or "").lower() == "ollama" and os.getenv("OLLAMA_BASE_URL"):
            fallback_base_url = os.getenv("OLLAMA_BASE_URL")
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
            fallback_api_key=llm_data.get("fallback_api_key") or os.getenv("OCTO_FALLBACK_API_KEY"),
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
            fast_path_intents=jev_intents,
            base_url=os.getenv("OCTO_JEV_BASE_URL", jev_data.get("base_url", "https://openrouter.ai/api/v1")),
            model=os.getenv("OCTO_JEV_MODEL", jev_data.get("model", "typesafe/jev-1.16")),
            api_key_env=jev_data.get("api_key_env", "OPENROUTER_API_KEY"),
            timeout=float(os.getenv("OCTO_JEV_TIMEOUT", jev_data.get("timeout", 10.0))),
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
                protocol_version=s.get("protocol_version", MCP_PROTOCOL_VERSION),
                env=s.get("env", {}),
                timeout=s.get("timeout", 30),
                auth_token_env=s.get("auth_token_env"),
            ))

        mcp_cfg = MCPConfig(
            enabled=mcp_data.get("enabled", True),
            protocol_version=mcp_data.get("protocol_version", MCP_PROTOCOL_VERSION),
            servers=mcp_servers
        )

        # Root fields
        plugins_dir = data.get("plugins_dir", "plugins")
        wiki_dir = data.get("wiki_dir", "data/wiki")
        log_level = os.getenv("OCTO_LOG_LEVEL", data.get("log_level", "INFO")).upper()
        h = data.get("harness", {})
        harness_cfg = HarnessConfig(
            max_risk=h.get("max_risk", "moderate"),
            deny_tools=list(h.get("deny_tools", [])),
            max_tool_calls=int(h.get("max_tool_calls", 25)),
            max_output_chars=int(h.get("max_output_chars", 20000)),
        )
        lr = data.get("learning", {})
        learning_cfg = LearningConfig(
            enabled=bool(lr.get("enabled", True)),
            auto_approve=bool(lr.get("auto_approve", False)),
            allow_scripts=bool(lr.get("allow_scripts", False)),
        )

        return cls(
            llm=llm_cfg,
            jev=jev_cfg,
            mcp=mcp_cfg,
            harness=harness_cfg,
            learning=learning_cfg,
            plugins_dir=plugins_dir,
            wiki_dir=wiki_dir,
            tools_dirs=list(data.get("tools_dirs", ["tools"])),
            skills_dirs=list(data.get("skills_dirs", ["skills", "data/skills"])),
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
