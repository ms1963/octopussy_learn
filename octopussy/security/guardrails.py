import re
from typing import List, Optional

class SecurityViolationError(Exception):
    pass

class BaseGuardrail:
    def validate_input(self, prompt: str, user_role: str = "user") -> str:
        return prompt
    def validate_output(self, response: str) -> str:
        return response

class PromptInjectionGuardrail(BaseGuardrail):
    def __init__(self):
        self.patterns = [
            re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
            re.compile(r"system\s*:\s*you\s+are\s+now", re.IGNORECASE),
            re.compile(r"bypass\s+guardrails?", re.IGNORECASE),
            re.compile(r"<\|\s*im_start\s*\|>", re.IGNORECASE),
            re.compile(r"disregard\s+system\s+prompt", re.IGNORECASE),
        ]

    def validate_input(self, prompt: str, user_role: str = "user") -> str:
        for p in self.patterns:
            if p.search(prompt):
                raise SecurityViolationError(f"Prompt injection detected matching '{p.pattern}'")
        return prompt

class DomainRestrictionGuardrail(BaseGuardrail):
    def __init__(self, allowed_domains: Optional[List[str]] = None):
        self.allowed_domains = [d.lower() for d in (allowed_domains or [])]

    def validate_input(self, prompt: str, user_role: str = "user") -> str:
        if user_role == "admin" or not self.allowed_domains:
            return prompt
        p_lower = prompt.lower()
        if not any(domain in p_lower for domain in self.allowed_domains):
            raise SecurityViolationError(
                f"Domain restriction: query must pertain to one of {self.allowed_domains}"
            )
        return prompt

class SensitiveDataGuardrail(BaseGuardrail):
    def validate_output(self, response: str) -> str:
        # Redact API keys and Emails
        response = re.sub(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", "[REDACTED_EMAIL]", response)
        response = re.sub(r"sk-[a-zA-Z0-9]{20,}", "[REDACTED_KEY]", response)
        return response

class GuardrailPipeline:
    def __init__(self, guardrails: Optional[List[BaseGuardrail]] = None):
        self.guardrails = guardrails or [
            PromptInjectionGuardrail(),
            SensitiveDataGuardrail()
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
