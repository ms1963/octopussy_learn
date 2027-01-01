"""
Background answering of incoming channel messages.

ChannelListener polls the enabled channels (Telegram getUpdates, IMAP UNSEEN mails and
the plugin adapters listed in channels.poll_adapters), lets the configured agent answer
every message from an allowed sender and sends the reply back over the same channel.

Who may talk to the agent:
- Telegram: channels.telegram.allowed_chat_ids. Empty = nobody, ["*"] = everybody.
- E-mail:   channels.email.allowed_senders. Addresses, "*@example.com" or "*".
            Empty = nobody.
- Plugin adapters in poll_adapters: every sender (the plugin decides what it delivers).
Messages from other senders are ignored and logged.

Every answer runs with role "user" (RBAC cap security.user_max_risk, no approver, so
dangerous tools are refused) and is booked on the token budget of "<channel>:<sender>".
"""

import logging
import threading
import time
from email.utils import parseaddr
from typing import Callable, Dict, List, Optional

logger = logging.getLogger("octopussy.channels.listener")

AnswerFn = Callable[[str, str, str], str]   # (text, sender, channel) -> reply

INSTRUCTIONS = ("You answer a message that arrived over the {channel} channel from '{sender}'. "
                "Answer briefly and in the language of the message. Use tools when they help; "
                "never invent tool results.")
FAILURE_REPLY = "Sorry, the agent could not answer this message right now."


def default_answer(cfg=None) -> AnswerFn:
    """Answer with the configured agent (run_agent_task, role 'user', budget '<channel>:<sender>')."""
    def answer(text: str, sender: str, channel: str) -> str:
        from octopussy.runtime import run_agent_task
        return run_agent_task(text, cfg=cfg, user_id=f"{channel}:{sender}", role="user",
                              instructions=INSTRUCTIONS.format(channel=channel, sender=sender))
    return answer


def sender_allowed(sender: str, allowed: List[str]) -> bool:
    """True when `sender` matches one entry of `allowed` ("*", exact value, "*@domain")."""
    value = (sender or "").strip().lower()
    if not value:
        return False
    for entry in allowed or []:
        e = str(entry).strip().lower()
        if not e:
            continue
        if e == "*" or e == value:
            return True
        if e.startswith("*@") and value.endswith(e[1:]):
            return True
    return False


class ChannelListener:
    """Polls channels in background threads and answers incoming messages."""

    def __init__(self, cfg=None, gateway=None, answer_fn: Optional[AnswerFn] = None,
                 plugin_poll_interval: float = 5.0):
        if cfg is None:
            from octopussy.config import get_config
            cfg = get_config()
        if gateway is None:
            from octopussy.channels.gateway import ChannelGateway
            gateway = ChannelGateway.get_instance()
        self.cfg = cfg
        self.gateway = gateway
        self.answer_fn = answer_fn or default_answer(cfg)
        self.plugin_poll_interval = plugin_poll_interval
        self.errors: List[str] = []
        self.handled = 0
        self._threads: List[threading.Thread] = []
        self._stop = threading.Event()

    # -- configuration ------------------------------------------------------------------
    def channels(self) -> Dict[str, float]:
        """Channel name -> poll interval for every channel that should be answered."""
        ch = self.cfg.channels
        out: Dict[str, float] = {}
        if ch.telegram.enabled:
            out["telegram"] = max(0.2, float(ch.telegram.poll_interval))
        if ch.email.enabled:
            out["email"] = max(1.0, float(ch.email.poll_interval))
        for name in ch.poll_adapters:
            out.setdefault(name, self.plugin_poll_interval)
        return out

    def _allowed(self, channel: str, sender: str) -> bool:
        ch = self.cfg.channels
        if channel == "telegram":
            return sender_allowed(sender, ch.telegram.allowed_chat_ids)
        if channel == "email":
            return sender_allowed(sender, ch.email.allowed_senders)
        return channel in ch.poll_adapters

    # -- one poll ------------------------------------------------------------------------
    def poll_once(self, channel: str) -> Optional[Dict[str, str]]:
        """
        Fetch at most one message of `channel`, answer it and send the reply.
        Returns None when nothing arrived, else a dict with status "answered",
        "refused" (sender not allowed), "ignored" (empty text) or "failed".
        Raises ChannelError when the channel itself cannot be reached.
        """
        adapter = self.gateway.adapters.get(channel)
        info = self.gateway.configs.get(channel)
        if adapter is None or (info is not None and not info.enabled):
            from octopussy.channels.gateway import ChannelError
            status = info.status if info is not None else "not registered"
            raise ChannelError(f"Channel '{channel}' is not active ({status}).")
        msg = adapter.receive()
        if not msg:
            return None
        raw_sender = str(msg.get("sender", "") or "")
        sender = (parseaddr(raw_sender)[1] or raw_sender) if channel == "email" else raw_sender
        text = str(msg.get("text", "") or "").strip()
        if not text:
            return {"channel": channel, "sender": sender, "status": "ignored"}
        if not self._allowed(channel, sender):
            logger.warning("Ignored %s message from '%s': sender not in the allow-list.", channel, sender)
            return {"channel": channel, "sender": sender, "status": "refused"}
        status = "answered"
        try:
            reply = self.answer_fn(text, sender, channel)
        except Exception as e:                       # LLM missing, budget used up, agent error
            logger.warning("Agent could not answer %s message from '%s': %s", channel, sender, e)
            reply, status = FAILURE_REPLY, "failed"
        if channel == "email":
            subject = str(msg.get("subject") or "")
            subject = subject if subject.lower().startswith("re:") else f"Re: {subject}".strip()
            adapter.send(sender, reply, subject=subject)
        else:
            adapter.send(sender, reply)
        self.handled += 1
        return {"channel": channel, "sender": sender, "status": status, "reply": reply}

    # -- background loop -----------------------------------------------------------------
    def _loop(self, channel: str, interval: float) -> None:
        failures = 0
        while not self._stop.is_set():
            try:
                result = self.poll_once(channel)
                failures = 0
                delay = 0.0 if result else interval      # drain a backlog quickly
            except Exception as e:
                failures += 1
                delay = min(interval * (2 ** min(failures, 8)), 300.0)
                message = f"{channel}: {e}"
                if not self.errors or self.errors[-1] != message:
                    self.errors.append(message)
                    self.errors[:] = self.errors[-50:]
                logger.warning("Channel %s poll failed (%d in a row): %s; next try in %.0f s",
                               channel, failures, e, delay)
            if delay:
                self._stop.wait(delay)

    def start(self) -> List[str]:
        """Start one thread per channel; returns the channel names that are polled."""
        names = []
        for channel, interval in self.channels().items():
            if channel == "telegram" and not self.cfg.channels.telegram.allowed_chat_ids:
                logger.warning("Telegram listener: channels.telegram.allowed_chat_ids is empty, "
                               "every message will be ignored.")
            if channel == "email" and not self.cfg.channels.email.allowed_senders:
                logger.warning("E-mail listener: channels.email.allowed_senders is empty, "
                               "every mail will be ignored.")
            t = threading.Thread(target=self._loop, args=(channel, interval),
                                 name=f"octopussy-listener-{channel}", daemon=True)
            t.start()
            self._threads.append(t)
            names.append(channel)
        if names:
            logger.info("Channel listener answering: %s", ", ".join(names))
        return names

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout)
        self._threads.clear()

    @property
    def running(self) -> bool:
        return any(t.is_alive() for t in self._threads)


__all__ = ["ChannelListener", "default_answer", "sender_allowed", "FAILURE_REPLY"]
