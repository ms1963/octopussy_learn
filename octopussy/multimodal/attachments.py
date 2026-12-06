import os
import mimetypes
import base64
from dataclasses import dataclass
from typing import Optional, Dict, Any

@dataclass
class FileAttachment:
    file_path: str
    mime_type: str
    file_size_bytes: int
    data_base64: Optional[str] = None
    media_category: str = "document"  # "image", "audio", "video", "document"

class AttachmentProcessor:
    """Processes image, audio, video and document attachments for agent prompts."""
    @staticmethod
    def process_file(file_path: str, embed_data: bool = False) -> FileAttachment:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        mime, _ = mimetypes.guess_type(file_path)
        mime = mime or "application/octet-stream"
        size = os.path.getsize(file_path)

        category = "document"
        if mime.startswith("image/"):
            category = "image"
        elif mime.startswith("audio/"):
            category = "audio"
        elif mime.startswith("video/"):
            category = "video"

        b64_data = None
        if embed_data and size < 10 * 1024 * 1024:  # max 10MB embed
            with open(file_path, "rb") as f:
                b64_data = base64.b64encode(f.read()).decode("ascii")

        return FileAttachment(
            file_path=file_path,
            mime_type=mime,
            file_size_bytes=size,
            data_base64=b64_data,
            media_category=category
        )
