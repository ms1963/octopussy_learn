from dataclasses import dataclass
from octopussy.llm.base import BaseLLMProvider, Message

@dataclass
class EvaluationReport:
    score: float
    verdict: str
    feedback: str

class LLMAsAJudge:
    """LLM-as-a-judge evaluation and guardrail scoring engine."""
    def __init__(self, llm: BaseLLMProvider):
        self.llm = llm

    def evaluate(self, task: str, response: str, criteria: str = "Accuracy and relevance") -> EvaluationReport:
        prompt = (
            f"Evaluate response for Task: '{task}' according to Criteria: '{criteria}'.\n"
            f"Candidate Response:\n{response}\n"
            "Respond in format:\nSCORE: <float 0.0 to 1.0>\nVERDICT: <PASS or FAIL>\nFEEDBACK: <brief critique>"
        )
        res = self.llm.generate([Message(role="user", content=prompt)]).content or ""
        score, verdict, feedback = None, None, ""
        for line in res.splitlines():
            line = line.strip().lstrip("*# ").replace("**", "")
            up = line.upper()
            if up.startswith("SCORE:"):
                try:
                    score = max(0.0, min(1.0, float(line.split(":", 1)[1].strip().split()[0])))
                except (ValueError, IndexError):
                    pass
            elif up.startswith("VERDICT:"):
                v = line.split(":", 1)[1].strip().upper()
                verdict = "PASS" if v.startswith("PASS") else ("FAIL" if v.startswith("FAIL") else None)
            elif up.startswith("FEEDBACK:"):
                feedback = line.split(":", 1)[1].strip()
        if score is None or verdict is None:
            # Fail closed: an answer that cannot be read is never counted as a pass.
            return EvaluationReport(score=0.0, verdict="FAIL",
                                    feedback=f"Judge answer could not be parsed: {res[:500]}")
        return EvaluationReport(score=score, verdict=verdict, feedback=feedback or res)
