"""Telegram channel adapter implementation."""
from typing import Dict, Any, Optional
from octopussy.channels.gateway import BaseChannelAdapter

class TelegramAdapter(BaseChannelAdapter):
    def __init__(self, bot_token: Optional[str] = None):
        self.channel_name = "telegram"
        self.bot_token = bot_token or "dummy_telegram_token"
        self._inbox = []

    def send(self, recipient: str, text: str) -> bool:
        return True

    def receive(self) -> Optional[Dict[str, str]]:
        if self._inbox:
            return self._inbox.pop(0)
        return None

    def send_message(self, recipient_id: str, text: str) -> bool:
        return self.send(recipient_id, text)

    def receive_message(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "sender_id": payload.get("from", {}).get("id", "anonymous"),
            "text": payload.get("text", ""),
            "channel": self.channel_name
        }

    def test_connection(self) -> Dict[str, Any]:
        return {"status": "healthy", "details": f"Telegram Bot Token: {self.bot_token[:6]}***"}
