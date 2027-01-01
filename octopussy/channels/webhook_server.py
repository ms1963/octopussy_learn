"""
Inbound webhook endpoint.

POST <channels.webhook.path> with a JSON body {"sender": "...", "text": "..."} and the
header  X-Octopussy-Signature: sha256=<hex HMAC-SHA256 of the raw body with the secret>.
The configured agent answers (role "user", budget "webhook:<sender>") and the response is
{"reply": "..."}. With channels.webhook.outbound_url the reply is also POSTed there
(signed the same way). GET /health answers {"status": "healthy"}.

The server refuses to start without channels.webhook.secret (OCTO_WEBHOOK_SECRET):
unsigned requests are never answered. Default bind address 127.0.0.1.
"""

import hashlib
import hmac
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler
try:
    from http.server import ThreadingHTTPServer
except ImportError:                                  # pragma: no cover
    from http.server import HTTPServer as ThreadingHTTPServer
from typing import Optional

from octopussy.channels.listener import AnswerFn, default_answer, FAILURE_REPLY

logger = logging.getLogger("octopussy.channels.webhook")

SIGNATURE_HEADER = "X-Octopussy-Signature"
MAX_BODY = 1024 * 1024


def sign(body: bytes, secret: str) -> str:
    """Value of the X-Octopussy-Signature header for `body`."""
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def signature_valid(body: bytes, header: Optional[str], secret: str) -> bool:
    if not header or not secret:
        return False
    return hmac.compare_digest(sign(body, secret), header.strip())


class WebhookServer:
    """Threaded HTTP server for inbound webhooks."""

    def __init__(self, cfg=None, answer_fn: Optional[AnswerFn] = None, gateway=None):
        if cfg is None:
            from octopussy.config import get_config
            cfg = get_config()
        self.cfg = cfg
        self.settings = cfg.channels.webhook
        self.answer_fn = answer_fn or default_answer(cfg)
        self.gateway = gateway
        self.httpd = None
        self._thread: Optional[threading.Thread] = None
        self.handled = 0

    @property
    def port(self) -> int:
        return self.httpd.server_address[1] if self.httpd else int(self.settings.port)

    @property
    def url(self) -> str:
        return f"http://{self.settings.bind_host}:{self.port}{self._path()}"

    def _path(self) -> str:
        path = self.settings.path or "/webhook"
        return path if path.startswith("/") else "/" + path

    def _forward(self, sender: str, reply: str) -> Optional[str]:
        """POST the reply to outbound_url; returns an error text or None."""
        if not self.settings.outbound_url:
            return None
        from octopussy.channels.gateway import WebhookAdapter
        try:
            WebhookAdapter(self.settings.outbound_url, self.settings.secret or "").send(sender, reply)
            return None
        except Exception as e:
            logger.warning("Forwarding webhook reply failed: %s", e)
            return str(e)

    def _make_handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                logger.debug("webhook %s - " + fmt, self.client_address[0], *args)

            def _reply(self, status: int, payload) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path.split("?")[0] == "/health":
                    return self._reply(200, {"status": "healthy", "service": "octopussy-webhook"})
                return self._reply(405 if self.path.split("?")[0] == server._path() else 404,
                                   {"error": "POST a signed JSON body"})

            def do_POST(self):
                if self.path.split("?")[0] != server._path():
                    return self._reply(404, {"error": "unknown path"})
                try:
                    length = int(self.headers.get("Content-Length", 0) or 0)
                except ValueError:
                    length = -1
                if length < 0 or length > MAX_BODY:
                    return self._reply(413, {"error": "body too large"})
                body = self.rfile.read(length) if length else b""
                if not signature_valid(body, self.headers.get(SIGNATURE_HEADER), server.settings.secret or ""):
                    logger.warning("Webhook request from %s with missing or wrong signature refused.",
                                   self.client_address[0])
                    return self._reply(401, {"error": "missing or invalid signature"})
                try:
                    data = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(data, dict):
                        raise ValueError("body must be a JSON object")
                except (ValueError, UnicodeDecodeError) as e:
                    return self._reply(400, {"error": f"invalid JSON: {e}"})
                text = str(data.get("text", "") or "").strip()
                sender = str(data.get("sender", "") or "anonymous").strip()[:200]
                if not text:
                    return self._reply(400, {"error": "field 'text' is required"})
                try:
                    reply, status = server.answer_fn(text, sender, "webhook"), "answered"
                except Exception as e:
                    logger.warning("Agent could not answer webhook from '%s': %s", sender, e)
                    reply, status = FAILURE_REPLY, "failed"
                server.handled += 1
                forward_error = server._forward(sender, reply)
                payload = {"reply": reply, "status": status}
                if server.settings.outbound_url:
                    payload["forwarded"] = forward_error is None
                return self._reply(200 if status == "answered" else 503, payload)

        return Handler

    def start(self) -> str:
        """Bind and serve in a background thread; returns the endpoint URL."""
        if not self.settings.secret:
            raise ValueError("channels.webhook.secret (OCTO_WEBHOOK_SECRET) is required for the inbound webhook.")
        self.httpd = ThreadingHTTPServer((self.settings.bind_host, int(self.settings.port)), self._make_handler())
        self.httpd.daemon_threads = True
        self._thread = threading.Thread(target=self.httpd.serve_forever, name="octopussy-webhook", daemon=True)
        self._thread.start()
        logger.info("Inbound webhook listening at %s", self.url)
        return self.url

    def stop(self) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
        if self._thread is not None:
            self._thread.join(5)
            self._thread = None


__all__ = ["WebhookServer", "sign", "signature_valid", "SIGNATURE_HEADER"]
