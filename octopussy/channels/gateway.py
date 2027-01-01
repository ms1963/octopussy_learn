"""
Unified Adapter Management & Gateway Architecture.
Implements GoF Adapter, Bridge, and Broker patterns.
Provides management, dynamic configuration, health probing, and message exchange
across external messaging channels, MCP tool transports, and custom model endpoints.
"""

import hashlib
import hmac
import json
import logging
import os
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, field

logger = logging.getLogger("octopussy.channels.gateway")

_SECRET_KEYS = ("token", "bot_token", "password", "secret", "secret_token", "api_key")


class ChannelError(RuntimeError):
    """A channel could not deliver or fetch a message. Raised instead of pretending success."""


@dataclass
class AdapterConfig:
    name: str
    adapter_type: str  # "channel" (telegram, email, webhook), "mcp", "llm_endpoint"
    enabled: bool = True
    config: Dict[str, Any] = field(default_factory=dict)
    status: str = "configured"  # "configured", "not_configured", "disabled", "error"
    description: str = ""


class BaseChannelAdapter(ABC):
    @abstractmethod
    def send(self, recipient: str, text: str) -> bool:
        pass

    @abstractmethod
    def receive(self) -> Optional[Dict[str, str]]:
        pass

    def test_connection(self) -> Dict[str, Any]:
        return {"status": "unknown", "details": "adapter offers no connection test"}


class WebhookAdapter(BaseChannelAdapter):
    """
    Outbound: HTTP POST of {"recipient", "text"} as JSON to endpoint_url. With a secret the body is
    signed: header X-Octopussy-Signature: sha256=<hex HMAC of the body>.
    Inbound: the web server (or any caller) pushes received events with push_inbound().
    """
    channel_name = "webhook"

    def __init__(self, endpoint_url: str, secret_token: str = "", timeout: float = 10.0):
        if not endpoint_url:
            raise ChannelError("Webhook needs an endpoint URL (OCTO_WEBHOOK_URL).")
        self.endpoint_url = endpoint_url
        self.secret_token = secret_token
        self.timeout = timeout
        self.inbox: List[Dict[str, str]] = []

    def send(self, recipient: str, text: str, **extra: Any) -> bool:
        body = json.dumps({"recipient": recipient, "text": text, **extra}).encode("utf-8")
        headers = {"Content-Type": "application/json", "User-Agent": "Octopussy-Webhook"}
        if self.secret_token:
            sig = hmac.new(self.secret_token.encode("utf-8"), body, hashlib.sha256).hexdigest()
            headers["X-Octopussy-Signature"] = f"sha256={sig}"
        req = urllib.request.Request(self.endpoint_url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if not 200 <= resp.status < 300:
                    raise ChannelError(f"Webhook {self.endpoint_url}: HTTP {resp.status}")
        except urllib.error.HTTPError as e:
            raise ChannelError(f"Webhook {self.endpoint_url}: HTTP {e.code}") from None
        except (urllib.error.URLError, OSError) as e:
            raise ChannelError(f"Webhook {self.endpoint_url} failed: {e}") from None
        return True

    def receive(self) -> Optional[Dict[str, str]]:
        return self.inbox.pop(0) if self.inbox else None

    def push_inbound(self, sender: str, text: str):
        self.inbox.append({"sender": sender, "text": text})

    def test_connection(self) -> Dict[str, Any]:
        return {"status": "configured", "details": f"POST target {self.endpoint_url} (not probed)"}


def _build_telegram(c: Dict[str, Any]) -> BaseChannelAdapter:
    from octopussy.channels.telegram import TelegramAdapter
    return TelegramAdapter(c.get("token", ""))


def _build_email(c: Dict[str, Any]) -> BaseChannelAdapter:
    from octopussy.channels.email_adapter import EmailAdapter
    if not c.get("host"):
        raise ChannelError("E-mail needs SMTP_HOST.")
    return EmailAdapter(smtp_host=c["host"], smtp_port=int(c.get("port") or 587), imap_host=c.get("imap_host"),
                        username=c.get("user"), password=c.get("password"), from_addr=c.get("from"),
                        imap_port=int(c.get("imap_port") or 993))


def _build_webhook(c: Dict[str, Any]) -> BaseChannelAdapter:
    return WebhookAdapter(c.get("endpoint_url", ""), c.get("secret", ""))


# Built-in channels: settings read from the environment, adapter factory.
_BUILTIN: Dict[str, Dict[str, Any]] = {
    "telegram": {
        "description": "Telegram Bot API (sendMessage / getUpdates)",
        "env": {"token": "TELEGRAM_BOT_TOKEN"},
        "required": ("token",),
        "factory": _build_telegram,
    },
    "email": {
        "description": "SMTP (send) and IMAP (receive) e-mail",
        "env": {"host": "SMTP_HOST", "port": "SMTP_PORT", "user": "SMTP_USER", "password": "SMTP_PASSWORD",
                "from": "SMTP_FROM", "imap_host": "IMAP_HOST", "imap_port": "IMAP_PORT"},
        "required": ("host",),
        "factory": _build_email,
    },
    "webhook": {
        "description": "Outbound HTTP POST webhook (HMAC-signed with a secret)",
        "env": {"endpoint_url": "OCTO_WEBHOOK_URL", "secret": "OCTO_WEBHOOK_SECRET"},
        "required": ("endpoint_url",),
        "factory": _build_webhook,
    },
}


def _settings_from_config(name: str, cfg) -> Dict[str, Any]:
    """Channel settings of the `channels` section of octopussy.json / config.yaml."""
    ch = getattr(cfg, "channels", None)
    if ch is None:
        return {}
    if name == "telegram":
        values = {"token": ch.telegram.bot_token}
    elif name == "email":
        e = ch.email
        values = {"host": e.smtp_host, "port": e.smtp_port if e.smtp_host else None, "user": e.username,
                  "password": e.password, "from": e.from_addr, "imap_host": e.imap_host,
                  "imap_port": e.imap_port if e.imap_host else None}
    elif name == "webhook":
        values = {"endpoint_url": ch.webhook.outbound_url, "secret": ch.webhook.secret}
    else:
        values = {}
    return {k: v for k, v in values.items() if v not in (None, "")}


def _masked(config: Dict[str, Any]) -> Dict[str, Any]:
    return {k: ("********" if (k in _SECRET_KEYS and v) else v) for k, v in config.items()}


class ChannelGateway:
    """
    GoF Adapter & Broker Pattern:
    Manages channel adapters, routing, health status, and dynamic adapter registration.
    Built-in channels are only active when really configured (environment or configure_adapter).
    """
    _instance = None

    def __init__(self, config=None):
        self.adapters: Dict[str, BaseChannelAdapter] = {}
        self.configs: Dict[str, AdapterConfig] = {}
        self._factories: Dict[str, Callable[[Dict[str, Any]], BaseChannelAdapter]] = {}
        if config is None:
            from octopussy.config import get_config
            config = get_config()
        self._init_default_adapters(config)

    @classmethod
    def get_instance(cls) -> 'ChannelGateway':
        if cls._instance is None:
            cls._instance = ChannelGateway()
        return cls._instance

    def _init_default_adapters(self, config=None):
        for name, spec in _BUILTIN.items():
            # Configuration file first, environment variables win.
            settings = _settings_from_config(name, config)
            settings.update({k: os.environ[v] for k, v in spec["env"].items() if os.environ.get(v)})
            self._factories[name] = spec["factory"]
            self.configs[name] = AdapterConfig(name=name, adapter_type="channel", enabled=False,
                                               config=settings, status="not_configured",
                                               description=spec["description"])
            if all(settings.get(k) for k in spec["required"]):
                self._activate(name)

    def _activate(self, name: str) -> None:
        cfg = self.configs[name]
        try:
            self.adapters[name] = self._factories[name](cfg.config)
            cfg.enabled, cfg.status = True, "configured"
        except Exception as e:
            self.adapters.pop(name, None)
            cfg.enabled, cfg.status = False, f"error: {e}"
            logger.warning("Channel '%s' not activated: %s", name, e)

    def register_adapter(self, channel_name: str, adapter: BaseChannelAdapter, config: Optional[AdapterConfig] = None):
        self.adapters[channel_name] = adapter
        self._factories.pop(channel_name, None)
        self.configs[channel_name] = config or AdapterConfig(
            name=channel_name, adapter_type="channel", enabled=True, description=f"Adapter for {channel_name}")
        logger.info(f"Channel adapter '{channel_name}' registered.")

    def configure_adapter(self, channel_name: str, enabled: Optional[bool] = None, settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if channel_name not in self.configs:
            raise KeyError(f"Adapter '{channel_name}' not found")
        cfg = self.configs[channel_name]
        if settings:
            cfg.config.update({k: v for k, v in settings.items() if v not in (None, "", "********")})
        if channel_name in self._factories and (settings or enabled):
            self._activate(channel_name)
        if enabled is False:
            cfg.enabled, cfg.status = False, "disabled"
        elif enabled and channel_name not in self._factories and channel_name in self.adapters:
            cfg.enabled, cfg.status = True, "configured"
        return self.get_adapter_info(channel_name)

    def get_adapter_info(self, channel_name: str, probe: bool = False) -> Dict[str, Any]:
        cfg = self.configs.get(channel_name)
        if not cfg:
            return {"name": channel_name, "status": "unknown"}
        adapter = self.adapters.get(channel_name)
        test_res: Dict[str, Any] = {}
        if probe and adapter is not None and cfg.enabled:
            try:
                test_res = adapter.test_connection()
            except Exception as e:
                test_res = {"status": "error", "details": str(e)}
        return {
            "name": cfg.name,
            "type": cfg.adapter_type,
            "enabled": cfg.enabled,
            "status": cfg.status,
            "description": cfg.description,
            "config": _masked(cfg.config),
            "probe": test_res
        }

    def list_adapters(self, probe: bool = False) -> List[Dict[str, Any]]:
        return [self.get_adapter_info(name, probe=probe) for name in self.configs.keys()]

    def send_message(self, channel_name: str, recipient: str, text: str, subject: Optional[str] = None) -> bool:
        """Deliver a message. Raises ChannelError/ValueError/KeyError instead of reporting false success."""
        cfg = self.configs.get(channel_name)
        if cfg and not cfg.enabled:
            raise ValueError(f"Channel '{channel_name}' is not active ({cfg.status}).")
        adapter = self.adapters.get(channel_name)
        if not adapter:
            raise KeyError(f"No adapter registered for channel '{channel_name}'")
        if subject is not None:
            return adapter.send(recipient, text, subject=subject)
        return adapter.send(recipient, text)

    def poll_and_process(self, channel_name: str, handler_func) -> Optional[str]:
        cfg = self.configs.get(channel_name)
        if cfg and not cfg.enabled:
            return None
        adapter = self.adapters.get(channel_name)
        if not adapter:
            return None
        msg = adapter.receive()
        if msg:
            sender = msg.get("sender", "unknown")
            text = msg.get("text", "")
            logger.info(f"Gateway received message from {channel_name}:{sender}")
            reply = handler_func(text)
            if getattr(adapter, "channel_name", "") == "email" and msg.get("subject") is not None:
                subject = msg.get("subject") or ""
                adapter.send(sender, reply, subject=subject if subject.lower().startswith("re:") else f"Re: {subject}")
            else:
                adapter.send(sender, reply)
            return reply
        return None
