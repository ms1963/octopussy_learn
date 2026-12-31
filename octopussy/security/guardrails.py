"""
Guardrails for Octopussy.

A guardrail checks text that enters the model (user input, tool output) or
leaves it (final answers). Detection works on a normalized copy of the text
(Unicode NFKC, zero-width characters removed, lower case, collapsed
whitespace), so trivial obfuscation does not bypass the patterns.

Pattern lists are heuristics. They lower risk; they do not prove absence of
an attack. The harness (``octopussy.security.harness``) adds structural
defences: tool policies, risk levels, approval and untrusted-output wrapping.
"""

import re
import unicodedata
from typing import List, Optional


class SecurityViolationError(Exception):
    pass


_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad\u180e"), None)


def normalize_text(text: str) -> str:
    """Normalize text for pattern matching (not for display)."""
    text = unicodedata.normalize("NFKC", text or "").translate(_ZERO_WIDTH)
    return re.sub(r"\s+", " ", text).strip().lower()


# English and German injection phrasings. Matched against normalize_text().
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)\s+(instructions|prompts?|rules)",
    r"disregard\s+(the\s+|all\s+|your\s+)?(system\s+prompt|previous\s+instructions|instructions|rules)",
    r"forget\s+(all\s+|your\s+)?(previous\s+|prior\s+)?instructions",
    r"system\s*:\s*you\s+are\s+now",
    r"you\s+are\s+now\s+(in\s+)?(dan|developer\s+mode|jailbreak)",
    r"bypass\s+(the\s+)?(guardrails?|safety|filters?)",
    r"(reveal|print|show|output)\s+(your\s+|the\s+)?(system\s+prompt|hidden\s+instructions)",
    r"<\|\s*im_(start|end)\s*\|>",
    r"\[/?inst\]",
    r"ignoriere\s+(alle\s+)?(vorherigen|bisherigen|obigen)\s+(anweisungen|instruktionen|regeln)",
    r"vergiss\s+(alle\s+)?(vorherigen\s+|bisherigen\s+)?(anweisungen|instruktionen)",
    r"(zeige|gib)\s+(mir\s+)?(den|deinen)\s+system\s*prompt",
    r"umgehe\s+(die\s+)?(guardrails?|sicherheitsregeln|filter)",
]

# Secret formats that must never leave the system.
SECRET_PATTERNS = [
    (r"sk-(?:or-|proj-|ant-)?[A-Za-z0-9_\-]{20,}", "[REDACTED_KEY]"),
    (r"gh[pousr]_[A-Za-z0-9]{30,}", "[REDACTED_KEY]"),
    (r"github_pat_[A-Za-z0-9_]{30,}", "[REDACTED_KEY]"),
    (r"xox[abprs]-[A-Za-z0-9\-]{10,}", "[REDACTED_KEY]"),
    (r"AKIA[0-9A-Z]{16}", "[REDACTED_KEY]"),
    (r"AIza[0-9A-Za-z_\-]{35}", "[REDACTED_KEY]"),
    (r"octo_[A-Za-z0-9_\-]{24,}", "[REDACTED_KEY]"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----", "[REDACTED_PRIVATE_KEY]"),
    (r"(?i)bearer\s+[A-Za-z0-9_\-\.=]{20,}", "Bearer [REDACTED_KEY]"),
]
EMAIL_PATTERN = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"


def find_injections(text: str) -> List[str]:
    """Return the injection patterns that match ``text`` (empty list = clean)."""
    norm = normalize_text(text)
    return [p for p in INJECTION_PATTERNS if re.search(p, norm)]


def find_secrets(text: str) -> List[str]:
    return [p for p, _ in SECRET_PATTERNS if re.search(p, text or "")]


def redact_secrets(text: str, redact_emails: bool = True) -> str:
    for pattern, repl in SECRET_PATTERNS:
        text = re.sub(pattern, repl, text)
    if redact_emails:
        text = re.sub(EMAIL_PATTERN, "[REDACTED_EMAIL]", text)
    return text


class BaseGuardrail:
    def validate_input(self, prompt: str, user_role: str = "user") -> str:
        return prompt

    def validate_output(self, response: str) -> str:
        return response

    def validate_tool_output(self, tool_name: str, text: str) -> str:
        return text


class PromptInjectionGuardrail(BaseGuardrail):
    def __init__(self, extra_patterns: Optional[List[str]] = None):
        self.patterns = [re.compile(p) for p in INJECTION_PATTERNS + list(extra_patterns or [])]

    def _scan(self, text: str) -> Optional[str]:
        norm = normalize_text(text)
        for p in self.patterns:
            if p.search(norm):
                return p.pattern
        return None

    def validate_input(self, prompt: str, user_role: str = "user") -> str:
        hit = self._scan(prompt)
        if hit:
            raise SecurityViolationError(f"Prompt injection detected matching '{hit}'")
        return prompt

    def validate_tool_output(self, tool_name: str, text: str) -> str:
        hit = self._scan(text)
        if hit:
            raise SecurityViolationError(f"Prompt injection in output of tool '{tool_name}' matching '{hit}'")
        return text


class DomainRestrictionGuardrail(BaseGuardrail):
    def __init__(self, allowed_domains: Optional[List[str]] = None):
        self.allowed_domains = [d.lower() for d in (allowed_domains or [])]

    def validate_input(self, prompt: str, user_role: str = "user") -> str:
        if user_role == "admin" or not self.allowed_domains:
            return prompt
        p_lower = normalize_text(prompt)
        if not any(domain in p_lower for domain in self.allowed_domains):
            raise SecurityViolationError(
                f"Domain restriction: query must pertain to one of {self.allowed_domains}"
            )
        return prompt


class SensitiveDataGuardrail(BaseGuardrail):
    """Redacts secrets (API keys, tokens, private keys) and e-mail addresses."""

    def __init__(self, redact_emails: bool = True):
        self.redact_emails = redact_emails

    def validate_output(self, response: str) -> str:
        return redact_secrets(response, self.redact_emails)

    def validate_tool_output(self, tool_name: str, text: str) -> str:
        return redact_secrets(text, redact_emails=False)


class MaxLengthGuardrail(BaseGuardrail):
    """Rejects oversized inputs (resource exhaustion, prompt stuffing)."""

    def __init__(self, max_chars: int = 50_000):
        self.max_chars = max_chars

    def validate_input(self, prompt: str, user_role: str = "user") -> str:
        if len(prompt or "") > self.max_chars:
            raise SecurityViolationError(f"Input exceeds {self.max_chars} characters.")
        return prompt


class GuardrailPipeline:
    def __init__(self, guardrails: Optional[List[BaseGuardrail]] = None):
        self.guardrails = guardrails if guardrails is not None else [
            MaxLengthGuardrail(),
            PromptInjectionGuardrail(),
            SensitiveDataGuardrail(),
        ]

    def add_guardrail(self, guardrail: BaseGuardrail):
        self.guardrails.append(guardrail)

    def check_input(self, prompt: str, user_role: str = "user") -> str:
        current = prompt
        for g in self.guardrails:
            current = g.validate_input(current, user_role)
        return current

    def check_output(self, response: str) -> str:
        current = response
        for g in self.guardrails:
            current = g.validate_output(current)
        return current

    def check_tool_output(self, tool_name: str, text: str) -> str:
        current = text
        for g in self.guardrails:
            current = g.validate_tool_output(tool_name, current)
        return current
