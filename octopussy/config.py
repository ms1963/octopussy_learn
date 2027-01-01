import os
import re
import json
import logging
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from octopussy.utils import yaml

logger = logging.getLogger("octopussy.config")


def _default_model(provider: str) -> str:
    """Current default model of a provider (used when the configuration names none)."""
    try:
        from octopussy.llm.configurator import SUPPORTED_PROVIDERS
        profile = SUPPORTED_PROVIDERS.get(provider)
        if profile:
            return profile.default_model
    except Exception:
        pass
    return "openai/gpt-5.4-mini"


@dataclass
class LLMConfig:
    provider: str = "openrouter"
    model: str = "openai/gpt-5.4-mini"
    base_url: Optional[str] = "https://openrouter.ai/api/v1"
    api_key: Optional[str] = None
    fallback_provider: Optional[str] = "ollama"
    fallback_model: Optional[str] = "ollama/gemma4:12b"
    fallback_base_url: Optional[str] = "http://localhost:11434"
    fallback_api_key: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 2048
    fallback_models: List[str] = field(default_factory=list)  # more models of the fallback provider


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
    cwd: Optional[str] = None             # working folder of a stdio server (default: folder of the config file)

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
class ResilienceConfig:
    """Protection of every LLM call: circuit breaker per provider, retry with backoff, rate limit."""
    failure_threshold: int = 3          # consecutive failures before a provider's breaker opens
    recovery_time: float = 30.0         # seconds until an open breaker lets one request through
    max_retries: int = 1                # retries per provider before the next fallback is tried
    base_delay: float = 0.5
    max_delay: float = 10.0
    exponential_factor: float = 2.0
    jitter: bool = True
    retry_on: List[str] = field(default_factory=list)  # exception class names; empty = all errors
    max_requests: int = 120             # LLM requests per window (0 = unlimited)
    window_seconds: float = 60.0


@dataclass
class MemoryConfig:
    wiki_dir: str = ""                  # empty = <data_dir>/wiki
    auto_synthesis: bool = True         # wiki_write refreshes INDEX.md after every page
    working_memory_max_turns: int = 30  # turns of a session kept as context
    sessions_dir: str = ""              # empty = <data_dir>/sessions


@dataclass
class WorkflowsConfig:
    default_engine: str = "react"       # agent for UI, CLI run/agent, scheduler, channels: react | plan_execute
    max_iterations: int = 8             # ReACT steps per run (plan_execute: per step)
    max_plan_steps: int = 5             # plan_execute only
    max_agents: int = 8                 # largest team allowed by `octopussy team`
    parallel_workers: int = 4           # threads of the "parallel" team pattern
    max_rounds: int = 6                 # team defaults, a team file can override them
    max_delegations: int = 12
    max_seconds: float = 600.0


@dataclass
class WebhookChannelConfig:
    enabled: bool = False               # inbound HTTP endpoint (answers with the agent's reply)
    bind_host: str = "127.0.0.1"
    port: int = 8088
    path: str = "/webhook"
    secret: Optional[str] = None        # HMAC-SHA256 key; requests must carry X-Octopussy-Signature
    outbound_url: Optional[str] = None  # also POST every reply to this URL (optional)


@dataclass
class TelegramChannelConfig:
    enabled: bool = False               # poll getUpdates and answer every message with the agent
    bot_token: Optional[str] = None
    poll_interval: float = 2.0
    allowed_chat_ids: List[str] = field(default_factory=list)  # ["*"] = everybody


@dataclass
class EmailChannelConfig:
    enabled: bool = False               # poll IMAP (UNSEEN) and answer every mail with the agent
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    imap_host: Optional[str] = None
    imap_port: int = 993
    username: Optional[str] = None
    password: Optional[str] = None
    from_addr: Optional[str] = None
    poll_interval: float = 30.0
    allowed_senders: List[str] = field(default_factory=list)   # addresses or "*@domain" or "*"


@dataclass
class ChannelsConfig:
    webhook: WebhookChannelConfig = field(default_factory=WebhookChannelConfig)
    telegram: TelegramChannelConfig = field(default_factory=TelegramChannelConfig)
    email: EmailChannelConfig = field(default_factory=EmailChannelConfig)
    poll_adapters: List[str] = field(default_factory=list)   # extra (plugin) adapters to poll and answer


@dataclass
class SchedulerConfig:
    enabled: bool = True
    persistence_path: str = ""          # empty = <data_dir>/scheduler/tasks.json
    tick_interval: float = 1.0
    timezone: str = ""                  # IANA zone for "at 16:00"/"daily 08:00", empty = system time zone


@dataclass
class SecurityConfig:
    require_login: bool = True          # web UI asks for an API key
    secret_key: Optional[str] = None     # signs login cookies; empty = random key in <data_dir>/auth
    session_hours: float = 12.0         # lifetime of a login cookie
    enforce_rbac: bool = True           # role "user": no admin endpoints, no tool above user_max_risk
    user_max_risk: str = "moderate"
    per_user_token_budget: int = 100_000   # 0 = unlimited
    global_token_budget: int = 1_000_000   # 0 = unlimited
    budget_period: str = "monthly"      # daily | monthly | total
    redact_pii: bool = True             # also redact e-mail addresses in answers (secrets always)
    max_input_chars: int = 50_000
    allowed_domains: List[str] = field(default_factory=list)   # hosts tools may reach; empty = all


@dataclass
class OctopussyConfig:
    llm: LLMConfig = field(default_factory=LLMConfig)
    jev: JevConfig = field(default_factory=JevConfig)
    mcp: MCPConfig = field(default_factory=MCPConfig)
    harness: HarnessConfig = field(default_factory=HarnessConfig)
    learning: LearningConfig = field(default_factory=LearningConfig)
    resilience: ResilienceConfig = field(default_factory=ResilienceConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    workflows: WorkflowsConfig = field(default_factory=WorkflowsConfig)
    channels: ChannelsConfig = field(default_factory=ChannelsConfig)
    scheduler: SchedulerConfig = field(default_factory=SchedulerConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    plugins_dir: str = "plugins"
    plugins_enabled: bool = True
    wiki_dir: str = ""                  # kept for compatibility; same as memory.wiki_dir
    data_dir: str = ""                  # empty = OCTOPUSSY_DATA_DIR or "data"
    base_dir: str = ""                  # folder relative paths are resolved against (config file folder)
    tools_dirs: List[str] = field(default_factory=lambda: ["tools"])
    skills_dirs: List[str] = field(default_factory=lambda: ["skills"])
    log_level: str = "INFO"
    source_path: Optional[str] = None   # file the configuration was loaded from

    # -- paths -----------------------------------------------------------------
    def resolve(self, path: str) -> str:
        """Absolute path; relative paths are taken relative to base_dir (config folder) or the cwd."""
        p = os.path.expanduser(str(path))
        if os.path.isabs(p):
            return os.path.normpath(p)
        return os.path.normpath(os.path.join(self.base_dir or os.getcwd(), p))

    def data_path(self, *parts: str) -> str:
        """Path inside the data folder. OCTOPUSSY_DATA_DIR wins over the file setting."""
        root = os.getenv("OCTOPUSSY_DATA_DIR") or self.data_dir or "data"
        return os.path.join(self.resolve(root), *parts)

    def wiki_path(self) -> str:
        explicit = os.getenv("OCTOPUSSY_WIKI_DIR") or self.memory.wiki_dir or self.wiki_dir
        return self.resolve(explicit) if explicit else self.data_path("wiki")

    def learned_skills_path(self) -> str:
        return self.data_path("skills")

    def agents_path(self) -> str:
        return self.data_path("agents")

    def sessions_path(self) -> str:
        explicit = os.getenv("OCTO_SESSIONS_DIR") or self.memory.sessions_dir
        return self.resolve(explicit) if explicit else self.data_path("sessions")

    def scheduler_path(self) -> str:
        p = self.scheduler.persistence_path
        return self.resolve(p) if p else self.data_path("scheduler", "tasks.json")

    def plugins_path(self) -> str:
        return self.resolve(os.getenv("OCTOPUSSY_PLUGINS_DIR") or self.plugins_dir or "plugins")

    @classmethod
    def load(cls, config_path: Optional[str] = None) -> "OctopussyConfig":
        """Load configuration resolving file, env vars, and defaults."""
        path = config_path or os.getenv("OCTOPUSSY_CONFIG", "octopussy.json")
        data: Dict[str, Any] = {}
        source = None

        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                try:
                    data = json.loads(content)
                except Exception:
                    data = yaml.safe_load(content) or {}
                for problem in check_config_data(data):
                    logger.warning("%s: %s", path, problem)
                data = expand_env(data)
                source = os.path.abspath(path)
                logger.info(f"Loaded Octopussy configuration from {path}")
            except Exception as e:
                logger.warning(f"Could not parse {path}: {e}")
        if not isinstance(data, dict):
            data = {}
        system = _section(data, "system")

        def root(key, default=None):
            """Root key, or the same key inside the `system` block (octopussy.json layout)."""
            if key in system and system[key] is not None:
                return system[key]
            v = data.get(key)
            return default if v is None else v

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

        model = os.getenv("OCTO_LLM_MODEL", llm_data.get("model")) or _default_model(provider)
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
            max_tokens=max_tokens,
            fallback_models=[str(m) for m in (llm_data.get("fallback_models") or [])],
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
        base_dir = os.path.dirname(os.path.abspath(source)) if source else os.getcwd()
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
                cwd=os.path.normpath(os.path.join(base_dir, os.path.expanduser(str(s.get("cwd") or ".")))),
            ))

        mcp_cfg = MCPConfig(
            enabled=mcp_data.get("enabled", True),
            protocol_version=mcp_data.get("protocol_version", MCP_PROTOCOL_VERSION),
            servers=mcp_servers
        )

        # Root fields
        plugins_dir = root("plugins_dir", "plugins")
        log_level = os.getenv("OCTO_LOG_LEVEL", root("log_level", "INFO")).upper()
        h = _section(data, "harness")
        harness_cfg = HarnessConfig(
            max_risk=h.get("max_risk", "moderate"),
            deny_tools=list(h.get("deny_tools", [])),
            max_tool_calls=int(h.get("max_tool_calls", 25)),
            max_output_chars=int(h.get("max_output_chars", 20000)),
        )
        lr = _section(data, "learning")
        learning_cfg = LearningConfig(
            enabled=_bool(lr.get("enabled", True)),
            auto_approve=_bool(lr.get("auto_approve", False)),
            allow_scripts=_bool(lr.get("allow_scripts", False)),
        )

        # Resilience
        rs = _section(data, "resilience")
        cb, bo, rl = _section(rs, "circuit_breaker"), _section(rs, "backoff"), _section(rs, "rate_limiter")
        resilience_cfg = ResilienceConfig(
            failure_threshold=int(cb.get("failure_threshold", 3)),
            recovery_time=float(cb.get("recovery_time", 30.0)),
            max_retries=int(bo.get("max_retries", 1)),
            base_delay=float(bo.get("base_delay", 0.5)),
            max_delay=float(bo.get("max_delay", 10.0)),
            exponential_factor=float(bo.get("exponential_factor", 2.0)),
            jitter=_bool(bo.get("jitter", True)),
            retry_on=[str(x) for x in (bo.get("retry_on") or cb.get("expected_exceptions") or [])],
            max_requests=int(rl.get("max_requests", 120)),
            window_seconds=float(rl.get("window_seconds", 60.0)),
        )

        # Memory
        mem = _section(data, "memory")
        wiki_dir = (mem.get("wiki_dir") or _section(mem, "wiki").get("root_path") or root("wiki_dir") or "")
        memory_cfg = MemoryConfig(
            wiki_dir=wiki_dir,
            auto_synthesis=_bool(mem.get("auto_synthesis", True)),
            working_memory_max_turns=int(_section(mem, "working_memory").get("max_turns",
                                                                              mem.get("max_turns", 30))),
            sessions_dir=mem.get("sessions_dir") or "",
        )

        # Workflows
        wf = _section(data, "workflows")
        co = _section(wf, "coordinator")
        engine = str(wf.get("default_engine", "react")).strip().lower()
        if engine not in AGENT_ENGINES:
            raise ValueError(f"workflows.default_engine must be one of {AGENT_ENGINES}, not '{engine}'")
        workflows_cfg = WorkflowsConfig(
            default_engine=engine,
            max_iterations=int(wf.get("max_iterations", 8)),
            max_plan_steps=int(wf.get("max_plan_steps", 5)),
            max_agents=int(wf.get("max_agents", root("subagent_limit", 8))),
            parallel_workers=int(co.get("parallel_workers", wf.get("parallel_workers", 4))),
            max_rounds=int(wf.get("max_rounds", 6)),
            max_delegations=int(wf.get("max_delegations", 12)),
            max_seconds=float(wf.get("max_seconds", 600.0)),
        )

        # Channels (environment variables fill what the file leaves open)
        ch = _section(data, "channels")
        wh, tg, em = _section(ch, "webhook"), _section(ch, "telegram"), _section(ch, "email")
        channels_cfg = ChannelsConfig(
            webhook=WebhookChannelConfig(
                enabled=_bool(os.getenv("OCTO_WEBHOOK_ENABLED", wh.get("enabled", False))),
                bind_host=str(os.getenv("OCTO_WEBHOOK_HOST") or wh.get("bind_host", "127.0.0.1")),
                port=int(os.getenv("OCTO_WEBHOOK_PORT", wh.get("port", 8088))),
                path=str(wh.get("path", "/webhook")),
                secret=wh.get("secret") or os.getenv("OCTO_WEBHOOK_SECRET") or None,
                outbound_url=wh.get("outbound_url") or os.getenv("OCTO_WEBHOOK_URL") or None,
            ),
            telegram=TelegramChannelConfig(
                enabled=_bool(os.getenv("OCTO_TELEGRAM_ENABLED", tg.get("enabled", False))),
                bot_token=tg.get("bot_token") or os.getenv("TELEGRAM_BOT_TOKEN") or None,
                poll_interval=float(tg.get("poll_interval", 2.0)),
                allowed_chat_ids=_str_list(tg.get("allowed_chat_ids") or os.getenv("OCTO_TELEGRAM_ALLOWED")),
            ),
            email=EmailChannelConfig(
                enabled=_bool(os.getenv("OCTO_EMAIL_ENABLED", em.get("enabled", False))),
                smtp_host=em.get("smtp_host") or os.getenv("SMTP_HOST") or None,
                smtp_port=int(em.get("smtp_port") or os.getenv("SMTP_PORT") or 587),
                imap_host=em.get("imap_host") or os.getenv("IMAP_HOST") or None,
                imap_port=int(em.get("imap_port") or os.getenv("IMAP_PORT") or 993),
                username=em.get("username") or os.getenv("SMTP_USER") or None,
                password=em.get("password") or os.getenv("SMTP_PASSWORD") or None,
                from_addr=em.get("from_addr") or os.getenv("SMTP_FROM") or None,
                poll_interval=float(em.get("poll_interval", 30.0)),
                allowed_senders=_str_list(em.get("allowed_senders") or os.getenv("OCTO_EMAIL_ALLOWED")),
            ),
            poll_adapters=_str_list(ch.get("poll_adapters")),
        )

        # Scheduler
        sc = _section(data, "scheduler")
        scheduler_cfg = SchedulerConfig(
            enabled=_bool(sc.get("enabled", sc.get("engine_enabled", True))),
            persistence_path=sc.get("persistence_path") or "",
            tick_interval=float(sc.get("tick_interval", 1.0)),
            timezone=str(sc.get("timezone") or ""),
        )

        # Security
        se = _section(data, "security")
        if se.get("enable_guardrails") is False:
            logger.warning("security.enable_guardrails=false ignored: guardrails are always on.")
        period = str(se.get("budget_period", "monthly")).lower()
        if period not in BUDGET_PERIODS:
            raise ValueError(f"security.budget_period must be one of {BUDGET_PERIODS}")
        security_cfg = SecurityConfig(
            require_login=_bool(os.getenv("OCTOPUSSY_REQUIRE_LOGIN", se.get("require_login", True))),
            secret_key=os.getenv("OCTO_SECRET_KEY") or se.get("secret_key") or None,
            session_hours=float(se.get("session_hours", 12.0)),
            enforce_rbac=_bool(se.get("enforce_rbac", True)),
            user_max_risk=str(se.get("user_max_risk", "moderate")),
            per_user_token_budget=int(os.getenv("OCTO_USER_TOKEN_BUDGET", se.get(
                "per_user_token_budget", se.get("token_budget_default", 100_000)))),
            global_token_budget=int(os.getenv("OCTO_GLOBAL_TOKEN_BUDGET", se.get(
                "global_token_budget", se.get("token_budget_global", 1_000_000)))),
            budget_period=period,
            redact_pii=_bool(se.get("redact_pii", se.get("redact_pii_and_secrets", True))),
            max_input_chars=int(se.get("max_input_chars", 50_000)),
            allowed_domains=_str_list(se.get("allowed_domains")),
        )

        return cls(
            llm=llm_cfg,
            jev=jev_cfg,
            mcp=mcp_cfg,
            harness=harness_cfg,
            learning=learning_cfg,
            resilience=resilience_cfg,
            memory=memory_cfg,
            workflows=workflows_cfg,
            channels=channels_cfg,
            scheduler=scheduler_cfg,
            security=security_cfg,
            plugins_dir=plugins_dir,
            plugins_enabled=_bool(root("plugins_enabled", True)),
            wiki_dir=wiki_dir,
            data_dir=str(root("data_dir", "") or ""),
            base_dir=base_dir,
            tools_dirs=list(root("tools_dirs", ["tools"])),
            skills_dirs=list(root("skills_dirs", ["skills"])),
            log_level=log_level,
            source_path=source,
        )


AGENT_ENGINES = ("react", "plan_execute")
BUDGET_PERIODS = ("daily", "monthly", "total")

# -- configuration check --------------------------------------------------------
# Every key OctopussyConfig.load() reads. None = scalar or list value, a dict = nested section,
# ANY = free-form mapping (e.g. environment variables of an MCP server).
ANY = "*"
_ROOT_KEYS = {k: None for k in ("plugins_dir", "plugins_enabled", "wiki_dir", "data_dir", "tools_dirs",
                                "skills_dirs", "log_level", "subagent_limit")}
_MCP_SERVER = {k: None for k in ("name", "transport", "command", "url", "protocol_version", "timeout",
                                 "auth_token_env", "cwd")}
_MCP_SERVER["env"] = ANY
CONFIG_SCHEMA: Dict[str, Any] = {
    **_ROOT_KEYS,
    "system": dict(_ROOT_KEYS),
    "llm": {k: None for k in ("provider", "model", "base_url", "api_key", "fallback_provider", "fallback_model",
                              "fallback_base_url", "fallback_api_key", "temperature", "max_tokens",
                              "fallback_models")},
    "jev": {k: None for k in ("enabled", "base_url", "model", "api_key_env", "timeout")},
    "mcp": {"enabled": None, "protocol_version": None, "servers": [_MCP_SERVER]},
    "harness": {k: None for k in ("max_risk", "deny_tools", "max_tool_calls", "max_output_chars")},
    "learning": {k: None for k in ("enabled", "auto_approve", "allow_scripts")},
    "resilience": {
        "circuit_breaker": {k: None for k in ("failure_threshold", "recovery_time", "expected_exceptions")},
        "backoff": {k: None for k in ("max_retries", "base_delay", "max_delay", "exponential_factor", "jitter",
                                      "retry_on")},
        "rate_limiter": {k: None for k in ("max_requests", "window_seconds")},
    },
    "memory": {"wiki_dir": None, "auto_synthesis": None, "max_turns": None, "sessions_dir": None,
               "working_memory": {"max_turns": None}, "wiki": {"root_path": None}},
    "workflows": {**{k: None for k in ("default_engine", "max_iterations", "max_plan_steps", "max_agents",
                                       "parallel_workers", "max_rounds", "max_delegations", "max_seconds")},
                  "coordinator": {"parallel_workers": None}},
    "channels": {
        "webhook": {k: None for k in ("enabled", "bind_host", "port", "path", "secret", "outbound_url")},
        "telegram": {k: None for k in ("enabled", "bot_token", "poll_interval", "allowed_chat_ids")},
        "email": {k: None for k in ("enabled", "smtp_host", "smtp_port", "imap_host", "imap_port", "username",
                                    "password", "from_addr", "poll_interval", "allowed_senders")},
        "poll_adapters": None,
    },
    "scheduler": {k: None for k in ("enabled", "engine_enabled", "persistence_path", "tick_interval", "timezone")},
    "security": {k: None for k in ("require_login", "secret_key", "session_hours", "enforce_rbac", "user_max_risk",
                                   "per_user_token_budget", "token_budget_default", "global_token_budget",
                                   "token_budget_global", "budget_period", "redact_pii", "redact_pii_and_secrets",
                                   "max_input_chars", "allowed_domains", "enable_guardrails")},
}
# Keys that are read but have no effect any more.
_NO_EFFECT_KEYS = {
    "jev.mode": "Jev only gives a routing hint; the key has no effect",
    "jev.confidence_threshold": "no effect", "jev.temperature_scaling": "no effect",
    "jev.calibration_window": "no effect", "jev.fast_path_intents": "no effect",
    "security.enable_guardrails": "guardrails are always on",
}
# Fields that hold secrets: a literal value there is committed to the file.
_SECRET_FIELDS = ("llm.api_key", "llm.fallback_api_key", "channels.webhook.secret", "channels.telegram.bot_token",
                  "channels.email.password", "security.secret_key")


def check_config_data(data: Any) -> List[str]:
    """
    Problems of a parsed configuration (before ${VAR} expansion): keys Octopussy does not read,
    keys without effect, literal secrets, unknown LLM providers and MCP transports.
    An empty list means every key in the file is used.
    """
    problems: List[str] = []
    if not isinstance(data, dict):
        return ["the file does not contain a mapping (JSON object / YAML mapping)"]

    def walk(node: Any, schema: Any, path: str) -> None:
        if schema is ANY or not isinstance(node, dict):
            return
        for key, value in node.items():
            p = f"{path}.{key}" if path else str(key)
            if p in _NO_EFFECT_KEYS:
                problems.append(f"{p}: {_NO_EFFECT_KEYS[p]}")
                continue
            if key not in schema:
                problems.append(f"{p}: unknown key (ignored)")
                continue
            sub = schema[key]
            if isinstance(sub, list):
                for i, item in enumerate(value or []):
                    walk(item, sub[0], f"{p}[{i}]")
            elif isinstance(sub, dict) or sub is ANY:
                if value is not None and not isinstance(value, dict):
                    problems.append(f"{p}: must be a section (mapping)")
                else:
                    walk(value or {}, sub, p)

    walk(data, CONFIG_SCHEMA, "")
    for dotted in _SECRET_FIELDS:
        node: Any = data
        for part in dotted.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        if isinstance(node, str) and node.strip() and not _ENV_REF.fullmatch(node.strip()):
            problems.append(f"{dotted}: literal secret in the file; use \"${{ENV_VAR}}\" instead")
    llm = _section(data, "llm")
    try:
        from octopussy.llm.configurator import LLMConfigurator
        for key in ("provider", "fallback_provider"):
            name = llm.get(key)
            if name and not _ENV_REF.search(str(name)) and LLMConfigurator.get_provider_profile(str(name)) is None:
                problems.append(f"llm.{key}: unknown provider '{name}' (a plugin may register it)")
    except Exception:                          # pragma: no cover - configurator import problems
        pass
    for i, srv in enumerate(_section(data, "mcp").get("servers") or []):
        if not isinstance(srv, dict):
            problems.append(f"mcp.servers[{i}]: must be a mapping")
            continue
        try:
            t = _mcp_transport(srv.get("transport"))
        except ValueError as e:
            problems.append(f"mcp.servers[{i}]: {e}")
            continue
        if t == "stdio" and not srv.get("command"):
            problems.append(f"mcp.servers[{i}]: stdio server needs 'command'")
        if t == "http" and not srv.get("url"):
            problems.append(f"mcp.servers[{i}]: http server needs 'url'")
    return problems


def read_config_file(path: str) -> Any:
    """Parse a JSON or YAML configuration file without expanding ${VAR} references."""
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    try:
        return json.loads(content)
    except Exception:
        return yaml.safe_load(content) or {}


def check_config_file(path: str) -> List[str]:
    """check_config_data() for a file, plus whether the loader accepts it."""
    try:
        data = read_config_file(path)
    except Exception as e:
        return [f"cannot be parsed: {e}"]
    problems = check_config_data(data)
    previous = logger.disabled
    logger.disabled = True                     # the problems are returned, not logged twice
    try:
        OctopussyConfig.load(path)
    except Exception as e:
        problems.append(f"rejected by the loader: {e}")
    finally:
        logger.disabled = previous
    return problems


_ENV_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::([^}]*))?\}")


def expand_env(value: Any) -> Any:
    """Replace ${VAR} and ${VAR:default} in every string of a parsed configuration."""
    if isinstance(value, dict):
        return {k: expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [expand_env(v) for v in value]
    if isinstance(value, str) and "${" in value:
        full = _ENV_REF.fullmatch(value.strip())
        if full:   # the whole value is one reference: unset without default -> None
            v = os.getenv(full.group(1))
            return v if v not in (None, "") else (full.group(2) if full.group(2) is not None else None)
        return _ENV_REF.sub(lambda m: os.getenv(m.group(1)) or (m.group(2) or ""), value)
    return value


def _section(data: Any, key: str) -> Dict[str, Any]:
    v = data.get(key) if isinstance(data, dict) else None
    return v if isinstance(v, dict) else {}


def _bool(v: Any) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return bool(v)


def _str_list(v: Any) -> List[str]:
    if not v:
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    return [str(x).strip() for x in v if str(x).strip()]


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
