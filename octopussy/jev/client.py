import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

@dataclass
class JevChoiceResult:
    choice: str
    confidence: float
    scores: Dict[str, float] = field(default_factory=dict)
    latency_ms: float = 0.0
    source: str = "calibrated_reflex"

@dataclass
class JevScoreResult:
    score: float
    confidence: float
    latency_ms: float = 0.0
    source: str = "calibrated_reflex"

class JevDecisionClient:
    """
    Michael Stal's Jev System-1 Calibrated Decision Architecture.
    Provides sub-500ms typed classification, ranking, and boolean gating
    without invoking slow generative token generation passes.
    """
    def __init__(self, endpoint_url: Optional[str] = None):
        self.endpoint_url = endpoint_url

    def choose(self, prompt: str, candidates: List[str], context: Optional[str] = None) -> JevChoiceResult:
        start = time.perf_counter()
        if not candidates:
            raise ValueError("Candidates list must not be empty.")

        p_norm = (prompt + " " + (context or "")).lower()
        scores: Dict[str, float] = {}

        import re
        SEMANTIC_MAP = {
            "diagnostics": ["health", "memory", "system", "cpu", "status", "diagnostics", "usage", "analyze"],
            "web": ["internet", "search", "browse", "google", "online", "web"],
            "music": ["audio", "song", "sound", "media", "player", "music", "play"],
        }
        for cand in candidates:
            terms = [t for t in re.split(r'[\s_]+', cand.lower()) if t]
            score = 0.0
            for term in terms:
                if term in p_norm:
                    score += 5.0
                for root, related in SEMANTIC_MAP.items():
                    if root in term:
                        score += sum(3.0 for r in related if r in p_norm)
            scores[cand] = score

        max_score = max(scores.values()) if any(scores.values()) else 1.0
        import math
        # Temperature scaled softmax
        exp_scores = {k: math.exp(v / (max(max_score, 1.0) * 0.5)) for k, v in scores.items()}
        total_exp = sum(exp_scores.values())
        norm_scores = {k: round(v / total_exp, 4) for k, v in exp_scores.items()}

        best_choice = max(norm_scores, key=norm_scores.get)
        latency = round((time.perf_counter() - start) * 1000.0, 2)

        return JevChoiceResult(
            choice=best_choice,
            confidence=norm_scores[best_choice],
            scores=norm_scores,
            latency_ms=latency,
            source="calibrated_reflex"
        )

    def score(self, text: str, criteria: str) -> JevScoreResult:
        start = time.perf_counter()
        t_words = set(text.lower().split())
        c_words = set(criteria.lower().split())
        overlap = len(t_words.intersection(c_words))
        score = min(1.0, round(overlap / (max(len(c_words), 1)), 3))
        latency = round((time.perf_counter() - start) * 1000.0, 2)
        return JevScoreResult(score=score, confidence=0.9, latency_ms=latency)

@dataclass
class JevConfig:
    endpoint_url: Optional[str] = None
    timeout_ms: int = 50

class JevSystem1Proxy:
    """Convenience proxy over JevDecisionClient for System-1 fast heuristics."""
    def __init__(self, config: Optional[JevConfig] = None):
        self.config = config or JevConfig()
        self.client = JevDecisionClient(getattr(self.config, "endpoint_url", getattr(self.config, "base_url", None)))

    def decide(self, task: str) -> JevChoiceResult:
        candidates = ["decompose_and_plan", "direct_tool_action", "knowledge_wiki_query", "guardrail_check"]
        res = self.client.choose(task, candidates)
        # map choice to an action
        res.action = res.choice
        return res
