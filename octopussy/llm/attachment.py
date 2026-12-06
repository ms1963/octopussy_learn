from dataclasses import dataclass, field
from typing import Optional, Dict, Any
import base64
import os
import mimetypes

@dataclass
class Attachment:
    """Represents a multimodal attachment (text, image, audio, video)."""
    type: str  # "text", "image", "audio", "video"
    filename: Optional[str] = None
    mime_type: Optional[str] = None
    text_content: Optional[str] = None
    data_bytes: Optional[bytes] = None
    data_base64: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        # Auto-detect mime_type if missing and filename provided
        if not self.mime_type and self.filename:
            guessed, _ = mimetypes.guess_type(self.filename)
            if guessed:
                self.mime_type = guessed

        # Infer type from mime_type if type not explicitly set or generic
        if not self.type or self.type == "file":
            if self.mime_type:
                if self.mime_type.startswith("image/"):
                    self.type = "image"
                elif self.mime_type.startswith("audio/"):
                    self.type = "audio"
                elif self.mime_type.startswith("video/"):
                    self.type = "video"
                elif self.mime_type.startswith("text/") or self.mime_type in ["application/json", "application/xml", "application/javascript"]:
                    self.type = "text"

        # Synchronize bytes and base64
        if self.data_bytes and not self.data_base64:
            self.data_base64 = base64.b64encode(self.data_bytes).decode("utf-8")
        elif self.data_base64 and not self.data_bytes:
            try:
                # Strip data URL prefix if present e.g. "data:image/png;base64,..."
                b64_str = self.data_base64
                if "," in b64_str:
                    header, b64_str = b64_str.split(",", 1)
                    if "data:" in header and ";base64" in header:
                        self.mime_type = header.split(";")[0].replace("data:", "")
                self.data_bytes = base64.b64decode(b64_str)
            except Exception:
                pass

        # If it's a text file and text_content is missing but we have bytes, decode it
        if self.type == "text" and not self.text_content and self.data_bytes:
            try:
                self.text_content = self.data_bytes.decode("utf-8", errors="replace")
            except Exception:
                pass

    @classmethod
    def from_text(cls, text: str, filename: str = "document.txt", mime_type: str = "text/plain") -> 'Attachment':
        return cls(
            type="text",
            filename=filename,
            mime_type=mime_type,
            text_content=text,
            data_bytes=text.encode("utf-8")
        )

    @classmethod
    def from_file(cls, path: str, explicit_type: Optional[str] = None) -> 'Attachment':
        if not os.path.exists(path):
            raise FileNotFoundError(f"Attachment file not found: {path}")
        filename = os.path.basename(path)
        mime, _ = mimetypes.guess_type(path)
        mime_type = mime or "application/octet-stream"

        att_type = explicit_type
        if not att_type:
            if mime_type.startswith("image/"):
                att_type = "image"
            elif mime_type.startswith("audio/"):
                att_type = "audio"
            elif mime_type.startswith("video/"):
                att_type = "video"
            else:
                att_type = "text"

        with open(path, "rb") as f:
            content_bytes = f.read()

        text_content = None
        if att_type == "text":
            try:
                text_content = content_bytes.decode("utf-8", errors="replace")
            except Exception:
                text_content = None

        return cls(
            type=att_type,
            filename=filename,
            mime_type=mime_type,
            data_bytes=content_bytes,
            text_content=text_content
        )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Attachment':
        return cls(
            type=data.get("type", "text"),
            filename=data.get("filename"),
            mime_type=data.get("mime_type"),
            text_content=data.get("text_content"),
            data_base64=data.get("data_base64") or data.get("content_base64"),
            metadata=data.get("metadata", {})
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type,
            "filename": self.filename,
            "mime_type": self.mime_type,
            "text_content": self.text_content,
            "data_base64": self.data_base64,
            "metadata": self.metadata
        }

    def format_as_text_context(self) -> str:
        """Formats the attachment information and content as contextual text for LLMs."""
        fname = self.filename or f"unnamed_{self.type}"
        mime = self.mime_type or f"unknown/{self.type}"
        size_str = f"{len(self.data_bytes)} bytes" if self.data_bytes else "unknown size"

        if self.type == "text" and self.text_content is not None:
            return f"--- Attached Text Document: {fname} ({mime}) ---\n{self.text_content}\n--- End of {fname} ---"
        elif self.type == "image":
            return f"[Attached Image: {fname} ({mime}, {size_str})]"
        elif self.type == "audio":
            duration = self.metadata.get("duration", "unknown")
            return f"[Attached Audio Recording: {fname} ({mime}, {size_str}, duration: {duration})]"
        elif self.type == "video":
            duration = self.metadata.get("duration", "unknown")
            return f"[Attached Video Media: {fname} ({mime}, {size_str}, duration: {duration})]"
        else:
            return f"[Attached File: {fname} ({mime}, {size_str})]"

    def to_openrouter_part(self) -> Dict[str, Any]:
        """Converts to OpenAI/OpenRouter chat completions multimodal content part."""
        if self.type == "text":
            return {
                "type": "text",
                "text": self.format_as_text_context()
            }
        elif self.type == "image":
            if self.data_base64:
                mime = self.mime_type or "image/jpeg"
                data_url = self.data_base64 if self.data_base64.startswith("data:") else f"data:{mime};base64,{self.data_base64}"
                return {
                    "type": "image_url",
                    "image_url": {
                        "url": data_url
                    }
                }
            return {
                "type": "text",
                "text": self.format_as_text_context()
            }
        elif self.type == "audio":
            # Native audio format if base64 available, else descriptive text part
            if self.data_base64:
                audio_format = "mp3"
                if self.mime_type:
                    if "wav" in self.mime_type:
                        audio_format = "wav"
                    elif "ogg" in self.mime_type:
                        audio_format = "ogg"
                raw_b64 = self.data_base64.split(",", 1)[1] if "," in self.data_base64 else self.data_base64
                return {
                    "type": "input_audio",
                    "input_audio": {
                        "data": raw_b64,
                        "format": audio_format
                    }
                }
            return {
                "type": "text",
                "text": self.format_as_text_context()
            }
        else: # video or other
            return {
                "type": "text",
                "text": self.format_as_text_context()
            }
