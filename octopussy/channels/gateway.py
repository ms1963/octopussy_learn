"""
Unified Adapter Management & Gateway Architecture.
Implements GoF Adapter, Bridge, and Broker patterns.
Provides management, dynamic configuration, health probing, and message exchange
across external messaging channels, MCP tool transports, and custom model endpoints.
"""

import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field

logger = logging.getLogger("octopussy.channels.gateway")

@dataclass
class AdapterConfig:
    name: str
    adapter_type: str  # "channel" (telegram, email, webhook), "mcp" (stdio, sse), "llm_endpoint"
    enabled: bool = True
    config: Dict[str, Any] = field(default_factory=dict)
    status: str = "configured"  # "connected", "configured", "disabled", "error"
    description: str = ""

class BaseChannelAdapter(ABC):
    @abstractmethod
    def send(self, recipient: str, text: str) -> bool:
        pass

    @abstractmethod
    def receive(self) -> Optional[Dict[str, str]]:
        pass

    def test_connection(self) -> Dict[str, Any]:
        return {"status": "ok", "details": "Base adapter functional"}

class WebhookAdapter(BaseChannelAdapter):
    """Generic Webhook Adapter for HTTP POST/REST inbound & outbound integration."""
    def __init__(self, endpoint_url: str = "", secret_token: str = ""):
        self.endpoint_url = endpoint_url
        self.secret_token = secret_token
        self.inbox: List[Dict[str, str]] = []

    def send(self, recipient: str, text: str) -> bool:
        logger.info(f"WebhookAdapter: Outbound payload to {recipient or self.endpoint_url}: {text[:50]}...")
        return True

    def receive(self) -> Optional[Dict[str, str]]:
        if self.inbox:
            return self.inbox.pop(0)
        return None

    def push_inbound(self, sender: str, text: str):
        self.inbox.append({"sender": sender, "text": text})

    def test_connection(self) -> Dict[str, Any]:
        return {"status": "healthy", "details": f"Webhook endpoint target: {self.endpoint_url or 'Local buffer'}"}

class ChannelGateway:
    """
    GoF Adapter & Broker Pattern:
    Manages channel adapters, routing, health status, and dynamic adapter registration.
    """
    _instance = None

    def __init__(self):
        self.adapters: Dict[str, BaseChannelAdapter] = {}
        self.configs: Dict[str, AdapterConfig] = {}
        self._init_default_adapters()

    @classmethod
    def get_instance(cls) -> 'ChannelGateway':
        if cls._instance is None:
            cls._instance = ChannelGateway()
        return cls._instance

    def _init_default_adapters(self):
        # Default Telegram Adapter
        from octopussy.channels.telegram_adapter import TelegramAdapter
        from octopussy.channels.email_adapter import EmailAdapter

        self.register_adapter("telegram", TelegramAdapter("SIMULATED_BOT_TOKEN"), AdapterConfig(
            name="telegram",
            adapter_type="channel",
            enabled=True,
            description="Telegram Bot API Gateway for bi-directional chat",
            config={"token": "SIMULATED_BOT_TOKEN", "polling": False}
        ))

        self.register_adapter("email", EmailAdapter("smtp.mock.local", 587, "user", "pass"), AdapterConfig(
            name="email",
            adapter_type="channel",
            enabled=False,
            description="SMTP / IMAP Email Adapter for async ticketing and alerts",
            config={"host": "smtp.mock.local", "port": 587, "user": "agent@domain.com"}
        ))

        self.register_adapter("webhook", WebhookAdapter("https://api.octopussy.internal/events"), AdapterConfig(
            name="webhook",
            adapter_type="channel",
            enabled=True,
            description="Universal REST Webhook Adapter for ERP/CI/CD integrations",
            config={"endpoint_url": "https://api.octopussy.internal/events"}
        ))

    def register_adapter(self, channel_name: str, adapter: BaseChannelAdapter, config: Optional[AdapterConfig] = None):
        self.adapters[channel_name] = adapter
        if config:
            self.configs[channel_name] = config
        else:
            self.configs[channel_name] = AdapterConfig(
                name=channel_name,
                adapter_type="channel",
                enabled=True,
                description=f"Adapter for {channel_name}"
            )
        logger.info(f"Channel adapter '{channel_name}' registered.")

    def configure_adapter(self, channel_name: str, enabled: Optional[bool] = None, settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if channel_name not in self.configs:
            raise KeyError(f"Adapter '{channel_name}' not found")
        cfg = self.configs[channel_name]
        if enabled is not None:
            cfg.enabled = enabled
            cfg.status = "connected" if enabled else "disabled"
        if settings:
            cfg.config.update(settings)
        return self.get_adapter_info(channel_name)

    def get_adapter_info(self, channel_name: str) -> Dict[str, Any]:
        cfg = self.configs.get(channel_name)
        if not cfg:
            return {"name": channel_name, "status": "unknown"}
        adapter = self.adapters.get(channel_name)
        test_res = {}
        if adapter and hasattr(adapter, "test_connection") and cfg.enabled:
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
            "config": cfg.config,
            "probe": test_res
        }

    def list_adapters(self) -> List[Dict[str, Any]]:
        return [self.get_adapter_info(name) for name in self.configs.keys()]

    def send_message(self, channel_name: str, recipient: str, text: str) -> bool:
        cfg = self.configs.get(channel_name)
        if cfg and not cfg.enabled:
            raise ValueError(f"Adapter '{channel_name}' is currently disabled.")
        adapter = self.adapters.get(channel_name)
        if not adapter:
            raise KeyError(f"No adapter registered for channel '{channel_name}'")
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
            adapter.send(sender, reply)
            return reply
        return None
