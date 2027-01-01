"""Telegram Bot API channel adapter (https://core.telegram.org/bots/api)."""
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

from octopussy.channels.gateway import BaseChannelAdapter, ChannelError


class TelegramAdapter(BaseChannelAdapter):
    """Real Telegram Bot API client: sendMessage, getUpdates, getMe."""
    channel_name = "telegram"

    def __init__(self, bot_token: str, api_base: str = "https://api.telegram.org", timeout: float = 10.0):
        if not bot_token:
            raise ChannelError("Telegram needs a bot token (TELEGRAM_BOT_TOKEN).")
        self.bot_token = bot_token
        self.base_url = f"{api_base.rstrip('/')}/bot{bot_token}"
        self.timeout = timeout
        self.last_update_id = 0

    def _call(self, method: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(f"{self.base_url}/{method}", data=data,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read().decode("utf-8")).get("description", "")
            except Exception:
                detail = ""
            raise ChannelError(f"Telegram {method}: HTTP {e.code} {detail}".strip()) from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise ChannelError(f"Telegram {method} failed: {e}") from None
        if not body.get("ok"):
            raise ChannelError(f"Telegram {method}: {body.get('description', 'not ok')}")
        return body.get("result")

    def send(self, recipient: str, text: str, **_: Any) -> bool:
        self._call("sendMessage", {"chat_id": recipient, "text": text})
        return True

    def receive(self) -> Optional[Dict[str, str]]:
        results = self._call("getUpdates", {"offset": self.last_update_id + 1, "limit": 1, "timeout": 0}) or []
        if not results:
            return None
        upd = results[0]
        self.last_update_id = upd.get("update_id", self.last_update_id)
        msg = upd.get("message") or {}
        return {"sender": str(msg.get("chat", {}).get("id", "")), "text": msg.get("text", "")}

    def test_connection(self) -> Dict[str, Any]:
        me = self._call("getMe")
        return {"status": "healthy", "details": f"bot @{me.get('username', '?')}"}


# Convenience alias
TelegramChannelAdapter = TelegramAdapter
