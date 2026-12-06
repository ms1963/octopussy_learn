import smtplib
import imaplib
import email
from typing import Optional, Dict
from email.mime.text import MIMEText
from octopussy.channels.gateway import BaseChannelAdapter

class EmailAdapter(BaseChannelAdapter):
    """Real SMTP & IMAP email integration."""
    def __init__(self, smtp_host: str = "localhost", smtp_port: int = 25, imap_host: Optional[str] = None, username: Optional[str] = None, password: Optional[str] = None, user: Optional[str] = None):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = user or username or "anonymous@octopussy.ai"
        self.imap_host = imap_host or smtp_host
        self.password = password or "" 

    def send(self, recipient: str, text: str) -> bool:
        msg = MIMEText(text)
        msg["Subject"] = "Octopussy Agent Dispatch"
        msg["From"] = self.username
        msg["To"] = recipient
        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as server:
                server.starttls()
                server.login(self.username, self.password)
                server.send_message(msg)
                return True
        except Exception:
            return False

    def receive(self) -> Optional[Dict[str, str]]:
        try:
            mail = imaplib.IMAP4_SSL(self.imap_host)
            mail.login(self.username, self.password)
            mail.select("inbox")
            status, messages = mail.search(None, "UNSEEN")
            mail_ids = messages[0].split()
            if mail_ids:
                latest = mail_ids[-1]
                res, data = mail.fetch(latest, "(RFC822)")
                raw = data[0][1]
                msg = email.message_from_bytes(raw)
                sender = msg.get("From", "unknown")
                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            body = part.get_payload(decode=True).decode()
                            break
                else:
                    body = msg.get_payload(decode=True).decode()
                mail.logout()
                return {"sender": sender, "text": body}
            mail.logout()
        except Exception:
            pass
        return None

# Convenience alias
EmailChannelAdapter = EmailAdapter
