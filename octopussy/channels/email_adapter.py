"""SMTP (send) and IMAP (receive) e-mail channel adapter."""
import email
import imaplib
import smtplib
from email.mime.text import MIMEText
from typing import Any, Dict, Optional

from octopussy.channels.gateway import BaseChannelAdapter, ChannelError


class EmailAdapter(BaseChannelAdapter):
    """Real SMTP and IMAP integration. Port 465 uses SMTP over TLS, other ports STARTTLS when offered."""
    channel_name = "email"

    def __init__(self, smtp_host: str = "localhost", smtp_port: int = 587, imap_host: Optional[str] = None,
                 username: Optional[str] = None, password: Optional[str] = None, user: Optional[str] = None,
                 from_addr: Optional[str] = None, imap_port: int = 993, timeout: float = 15.0):
        self.smtp_host = smtp_host
        self.smtp_port = int(smtp_port)
        self.username = user or username or ""
        self.password = password or ""
        self.from_addr = from_addr or self.username
        self.imap_host = imap_host or smtp_host
        self.imap_port = int(imap_port)
        self.timeout = timeout

    def _smtp(self):
        if self.smtp_port == 465:
            return smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, timeout=self.timeout)
        return smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=self.timeout)

    def send(self, recipient: str, text: str, subject: Optional[str] = None, **_: Any) -> bool:
        if not self.from_addr:
            raise ChannelError("E-mail needs a sender address (SMTP_FROM or SMTP_USER).")
        msg = MIMEText(text, _charset="utf-8")
        msg["Subject"] = subject or "Octopussy"
        msg["From"] = self.from_addr
        msg["To"] = recipient
        try:
            with self._smtp() as server:
                if self.smtp_port != 465:
                    server.ehlo()
                    if server.has_extn("starttls"):
                        server.starttls()
                        server.ehlo()
                if self.username:
                    server.login(self.username, self.password)
                server.send_message(msg)
        except (smtplib.SMTPException, OSError) as e:
            raise ChannelError(f"SMTP {self.smtp_host}:{self.smtp_port} failed: {e}") from None
        return True

    def receive(self) -> Optional[Dict[str, str]]:
        try:
            mail = imaplib.IMAP4_SSL(self.imap_host, self.imap_port)
            try:
                mail.login(self.username, self.password)
                mail.select("inbox")
                _, messages = mail.search(None, "UNSEEN")
                ids = messages[0].split() if messages and messages[0] else []
                if not ids:
                    return None
                _, data = mail.fetch(ids[-1], "(RFC822)")
                msg = email.message_from_bytes(data[0][1])
            finally:
                try:
                    mail.logout()
                except Exception:
                    pass
        except (imaplib.IMAP4.error, OSError) as e:
            raise ChannelError(f"IMAP {self.imap_host}:{self.imap_port} failed: {e}") from None
        body = ""
        part = next((p for p in msg.walk() if p.get_content_type() == "text/plain"), None) if msg.is_multipart() else msg
        if part is not None:
            payload = part.get_payload(decode=True) or b""
            body = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        return {"sender": msg.get("From", "unknown"), "subject": msg.get("Subject", ""), "text": body}

    def test_connection(self) -> Dict[str, Any]:
        try:
            with self._smtp() as server:
                server.noop()
        except (smtplib.SMTPException, OSError) as e:
            raise ChannelError(f"SMTP {self.smtp_host}:{self.smtp_port} unreachable: {e}") from None
        return {"status": "healthy", "details": f"SMTP {self.smtp_host}:{self.smtp_port} reachable"}


# Convenience alias
EmailChannelAdapter = EmailAdapter
