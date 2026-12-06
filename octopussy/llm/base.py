from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Iterator, Union
from octopussy.llm.attachment import Attachment

@dataclass
class Message:
    role: str  # "system", "user", "assistant"
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    attachments: List[Attachment] = field(default_factory=list)

    def add_attachment(self, attachment: Attachment):
        self.attachments.append(attachment)

    def get_full_text(self) -> str:
        """Returns the message text combined with text contexts from attachments."""
        parts = [self.content] if self.content else []
        for att in self.attachments:
            parts.append(att.format_as_text_context())
        return "\n\n".join(parts)

@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    raw_response: Dict[str, Any] = field(default_factory=dict)

class BaseLLMProvider(ABC):
    @abstractmethod
    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        pass

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
        """Default streaming fallback: calls generate() and yields the content."""
        resp = self.generate(messages, **kwargs)
        if resp.content:
            yield resp.content

    @abstractmethod
    def get_model_name(self) -> str:
        pass
