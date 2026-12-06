import json
import urllib.request
from typing import Optional, Dict
from octopussy.channels.gateway import BaseChannelAdapter

class TelegramAdapter(BaseChannelAdapter):
    """Real Telegram Bot API client."""
    def __init__(self, bot_token: str):
        self.bot_token = bot_token
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        self.last_update_id = 0

    def send(self, recipient: str, text: str) -> bool:
        url = f"{self.base_url}/sendMessage"
        payload = json.dumps({"chat_id": recipient, "text": text}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        req = urllib.request.Request(url, data=payload, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("ok", False)
        except Exception:
            return False

    def receive(self) -> Optional[Dict[str, str]]:
        url = f"{self.base_url}/getUpdates?offset={self.last_update_id + 1}&limit=1"
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                results = data.get("result", [])
                if results:
                    upd = results[0]
                    self.last_update_id = upd.get("update_id", self.last_update_id)
                    msg = upd.get("message", {})
                    chat_id = str(msg.get("chat", {}).get("id", ""))
                    text = msg.get("text", "")
                    return {"sender": chat_id, "text": text}
        except Exception:
            pass
        return None

# Convenience alias
TelegramChannelAdapter = TelegramAdapter
