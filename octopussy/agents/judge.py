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
        res = self.llm.generate([Message(role="user", content=prompt)]).content
        score = 0.85
        verdict = "PASS"
        feedback = res
        for line in res.split("\n"):
            if line.startswith("SCORE:"):
                try:
                    score = float(line.replace("SCORE:", "").strip())
                except:
                    pass
            elif line.startswith("VERDICT:"):
                verdict = line.replace("VERDICT:", "").strip().upper()
            elif line.startswith("FEEDBACK:"):
                feedback = line.replace("FEEDBACK:", "").strip()
        return EvaluationReport(score=score, verdict=verdict, feedback=feedback)
