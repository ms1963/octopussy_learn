"""
Background services of a running Octopussy: task scheduler, channel listener
(Telegram / e-mail / plugin adapters) and the inbound webhook server.

Used by `octopussy serve` (services only) and `octopussy ui` (web console + services).
Each service starts only when its configuration enables it:
- scheduler.enabled                      -> TaskScheduler loop (persisted tasks reloaded)
- channels.telegram.enabled / email.enabled / poll_adapters -> ChannelListener
- channels.webhook.enabled (+ secret)    -> WebhookServer on bind_host:port
"""

import logging
from typing import List, Optional

logger = logging.getLogger("octopussy.services")


class BackgroundServices:
    def __init__(self, cfg=None, gateway=None, scheduler=None, answer_fn=None):
        if cfg is None:
            from octopussy.config import get_config
            cfg = get_config()
        self.cfg = cfg
        self._gateway = gateway
        self._scheduler = scheduler
        self.answer_fn = answer_fn
        self.listener = None
        self.webhook = None
        self.started: List[str] = []
        self.errors: List[str] = []

    @property
    def gateway(self):
        if self._gateway is None:
            from octopussy.channels.gateway import ChannelGateway
            self._gateway = ChannelGateway.get_instance()
        return self._gateway

    @property
    def scheduler(self):
        if self._scheduler is None:
            from octopussy.scheduler.engine import TaskScheduler
            self._scheduler = TaskScheduler.get_instance()
        return self._scheduler

    def start(self, with_scheduler: bool = True) -> List[str]:
        """Start every enabled service; returns human-readable descriptions of what runs."""
        cfg = self.cfg
        from octopussy.runtime import apply_plugin_channels
        try:
            for name in apply_plugin_channels(cfg, self.gateway):
                self.started.append(f"plugin channel adapter '{name}' registered")
        except Exception as e:
            self.errors.append(f"plugins: {e}")

        if with_scheduler and cfg.scheduler.enabled:
            self.scheduler.start()
            self.started.append(f"scheduler ({len(self.scheduler.list_tasks())} task(s), "
                                f"persisted in {self.scheduler.persistence_path or 'memory only'})")

        from octopussy.channels.listener import ChannelListener
        self.listener = ChannelListener(cfg, self.gateway, answer_fn=self.answer_fn)
        channels = self.listener.start()
        if channels:
            self.started.append("channel listener: " + ", ".join(channels))

        if cfg.channels.webhook.enabled:
            from octopussy.channels.webhook_server import WebhookServer
            self.webhook = WebhookServer(cfg, answer_fn=self.answer_fn, gateway=self.gateway)
            try:
                self.started.append(f"inbound webhook: {self.webhook.start()}")
            except (ValueError, OSError) as e:
                self.errors.append(f"webhook: {e}")
                self.webhook = None
        for err in self.errors:
            logger.warning(err)
        return list(self.started)

    def stop(self) -> None:
        if self.listener is not None:
            self.listener.stop()
        if self.webhook is not None:
            self.webhook.stop()
        if self._scheduler is not None:
            self._scheduler.stop()


__all__ = ["BackgroundServices"]
