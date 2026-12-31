"""
Multi-agent patterns.

=====================  =====================================================
Pattern                Control flow
=====================  =====================================================
SupervisorTeam         A supervisor agent decides itself which worker gets
                       which subtask (tool ``delegate``), reads the results
                       and writes the answer. Workers cannot delegate.
SequentialTeam         Fixed chain (pipes and filters): each agent works on
                       the previous agent's result.
ParallelTeam           Fan-out / fan-in: all workers get the task at the
                       same time (threads), an aggregator merges.
ReviewLoop             Generator-critic: a writer drafts, a reviewer answers
                       APPROVED or gives feedback, up to ``max_rounds``.
DebateTeam             Several agents answer, see each other's answers for
                       some rounds, a judge agent decides.
BlackboardTeam         Agents contribute to a shared board in turns until a
                       controller says DONE.
HandoffTeam            The active agent hands the conversation to a peer
                       (tool ``handoff``) when the peer fits better.
=====================  =====================================================

All patterns share the same guardrails: one harness for every agent,
per-agent tool allow lists, inter-agent text passed as delimited data
(``as_data``), and a ``Budget`` (rounds, delegations, time).
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from octopussy.multiagent.core import AgentSpec, Budget, BudgetExceeded, Team, as_data
from octopussy.tools.base import ToolDefinition

APPROVED = "APPROVED"


@dataclass
class TeamResult:
    answer: str
    pattern: str
    rounds: int = 0
    details: Dict[str, str] = field(default_factory=dict)
    stopped_by_budget: bool = False


class _Pattern:
    pattern = "base"

    def __init__(self, team: Team, budget: Optional[Budget] = None):
        self.team = team
        self.budget = budget or Budget()

    def run(self, task: str) -> TeamResult:  # pragma: no cover - abstract
        raise NotImplementedError

    def __call__(self, task: str) -> str:
        return self.run(task).answer


# ---------------------------------------------------------------------------
class SupervisorTeam(_Pattern):
    """LLM-driven coordinator-worker: the supervisor delegates through a tool."""
    pattern = "supervisor"

    def __init__(self, team: Team, supervisor: str, budget: Optional[Budget] = None):
        super().__init__(team, budget)
        if supervisor not in team.specs:
            raise ValueError(f"supervisor '{supervisor}' is not in the team")
        self.supervisor = supervisor
        self.workers = [n for n in team.specs if n != supervisor]
        if not self.workers:
            raise ValueError("a supervisor team needs at least one worker")
        spec = team.specs[supervisor]
        roster = "\n".join(f"- {n}: {team.specs[n].role}" for n in self.workers)
        sup_spec = AgentSpec(
            name=spec.name, role=spec.role, llm=spec.llm, max_iterations=spec.max_iterations,
            instructions=(spec.instructions + "\n" if spec.instructions else "")
            + "You lead a team. Split the task, give each worker a self-contained subtask with the tool "
              "'delegate', check the results, then write the final answer yourself.\nWorkers:\n" + roster,
            allowed_tools=list(spec.allowed_tools or []) + ["delegate"],
        )
        registry = team.tool_registry.overlay([self._delegate_tool()])
        team.agents[supervisor] = team._build(sup_spec, registry)

    def _delegate_tool(self) -> ToolDefinition:
        def delegate(agent: str, task: str) -> str:
            if agent not in self.workers:
                return f"Unknown worker '{agent}'. Workers: {', '.join(self.workers)}"
            try:
                self.budget.take_delegation()
            except BudgetExceeded as e:
                return f"Delegation refused: {e}. Write the final answer with what you have."
            answer = self.team.ask(self.supervisor, agent, task)
            return as_data(agent, answer)

        return ToolDefinition(
            name="delegate",
            description="Give one worker of your team a self-contained subtask and receive its result.",
            parameters={"type": "object", "properties": {
                "agent": {"type": "string", "enum": self.workers, "description": "Worker name"},
                "task": {"type": "string", "description": "Complete subtask with all needed context"}},
                "required": ["agent", "task"], "additionalProperties": False},
            func=delegate, risk="safe", source="multiagent",
        )

    def run(self, task: str) -> TeamResult:
        self.budget.restart()
        answer = self.team.ask("user", self.supervisor, task)
        return TeamResult(answer, self.pattern, rounds=self.budget.delegations)


# ---------------------------------------------------------------------------
class SequentialTeam(_Pattern):
    """Pipes and filters: agent i+1 works on the result of agent i."""
    pattern = "sequential"

    def __init__(self, team: Team, order: Optional[List[str]] = None, budget: Optional[Budget] = None):
        super().__init__(team, budget)
        self.order = order or list(team.specs)
        for n in self.order:
            team.agent(n)

    def run(self, task: str) -> TeamResult:
        self.budget.restart()
        current = task
        details = {}
        prev = "user"
        for i, name in enumerate(self.order):
            self.budget.check_time()
            step_task = task if i == 0 else (
                f"Overall task: {task}\nYour step as {self.team.specs[name].role}: improve or continue the work "
                f"below and return the complete result.\n{as_data(prev, current)}")
            current = self.team.ask(prev, name, step_task)
            details[name] = current
            prev = name
        return TeamResult(current, self.pattern, rounds=len(self.order), details=details)


# ---------------------------------------------------------------------------
class ParallelTeam(_Pattern):
    """Fan-out to all workers in parallel, fan-in through an aggregator."""
    pattern = "parallel"

    def __init__(self, team: Team, aggregator: str, workers: Optional[List[str]] = None,
                 budget: Optional[Budget] = None, max_threads: int = 4):
        super().__init__(team, budget)
        self.aggregator = aggregator
        self.workers = workers or [n for n in team.specs if n != aggregator]
        self.max_threads = max(1, min(max_threads, len(self.workers)))
        team.agent(aggregator)

    def run(self, task: str) -> TeamResult:
        self.budget.restart()
        with ThreadPoolExecutor(max_workers=self.max_threads) as pool:
            futures = {n: pool.submit(self.team.ask, "user", n, task) for n in self.workers}
            results = {}
            for n, f in futures.items():
                try:
                    results[n] = f.result(timeout=self.budget.max_seconds)
                except Exception as e:
                    results[n] = f"(no result: {type(e).__name__}: {e})"
        material = "\n".join(as_data(n, r) for n, r in results.items())
        answer = self.team.ask("user", self.aggregator,
                               f"Task: {task}\nMerge the workers' results into one answer; "
                               f"resolve contradictions explicitly.\n{material}")
        return TeamResult(answer, self.pattern, rounds=1, details=results)


# ---------------------------------------------------------------------------
class ReviewLoop(_Pattern):
    """Generator-critic loop with an explicit approval token."""
    pattern = "review"

    def __init__(self, team: Team, writer: str, reviewer: str, budget: Optional[Budget] = None):
        super().__init__(team, budget)
        team.agent(writer)
        team.agent(reviewer)
        self.writer, self.reviewer = writer, reviewer

    @staticmethod
    def is_approved(review: str) -> bool:
        first = review.strip().splitlines()[0] if review.strip() else ""
        return re.match(rf"^\W*{APPROVED}\b", first.upper()) is not None

    def run(self, task: str) -> TeamResult:
        self.budget.restart()
        draft = self.team.ask("user", self.writer, task)
        for rnd in range(1, self.budget.max_rounds + 1):
            self.budget.check_time()
            review = self.team.ask(
                self.writer, self.reviewer,
                f"Task of the writer: {task}\nReview the draft. If it fully solves the task, answer with "
                f"{APPROVED} on the first line. Otherwise list concrete problems.\n{as_data(self.writer, draft)}")
            if self.is_approved(review):
                return TeamResult(draft, self.pattern, rounds=rnd, details={"review": review})
            draft = self.team.ask(
                self.reviewer, self.writer,
                f"Task: {task}\nRevise your draft according to the review and return the full new version."
                f"\n{as_data(self.writer, draft, 'previous_draft')}\n{as_data(self.reviewer, review, 'review')}")
        return TeamResult(draft, self.pattern, rounds=self.budget.max_rounds,
                          details={"review": "not approved within the round limit"}, stopped_by_budget=True)


# ---------------------------------------------------------------------------
class DebateTeam(_Pattern):
    """Debaters answer independently, then see each other's answers; a judge decides."""
    pattern = "debate"

    def __init__(self, team: Team, debaters: List[str], judge: str, rounds: int = 2,
                 budget: Optional[Budget] = None):
        super().__init__(team, budget)
        if len(debaters) < 2:
            raise ValueError("a debate needs at least two debaters")
        for n in debaters + [judge]:
            team.agent(n)
        self.debaters, self.judge, self.rounds = debaters, judge, max(1, rounds)

    def run(self, task: str) -> TeamResult:
        self.budget.restart()
        answers = {n: self.team.ask("user", n, task) for n in self.debaters}
        for _ in range(self.rounds - 1):
            self.budget.check_time()
            new = {}
            for n in self.debaters:
                others = "\n".join(as_data(o, a) for o, a in answers.items() if o != n)
                new[n] = self.team.ask("user", n, f"Task: {task}\nYour previous answer:\n{as_data(n, answers[n])}\n"
                                                  f"Other answers:\n{others}\nKeep or correct your answer; "
                                                  "give reasons.")
            answers = new
        material = "\n".join(as_data(n, a) for n, a in answers.items())
        verdict = self.team.ask("user", self.judge,
                                f"Task: {task}\nDecide which answer is best, or combine them, and give the final "
                                f"answer.\n{material}")
        return TeamResult(verdict, self.pattern, rounds=self.rounds, details=answers)


# ---------------------------------------------------------------------------
class BlackboardTeam(_Pattern):
    """Shared board; experts add entries in turns until the controller says DONE."""
    pattern = "blackboard"

    def __init__(self, team: Team, controller: str, experts: Optional[List[str]] = None,
                 budget: Optional[Budget] = None):
        super().__init__(team, budget)
        self.controller = controller
        self.experts = experts or [n for n in team.specs if n != controller]
        team.agent(controller)
        self.board: List[Dict[str, str]] = []

    def _render(self) -> str:
        if not self.board:
            return "(board is empty)"
        return "\n".join(as_data(e["agent"], e["entry"], "board_entry") for e in self.board)

    def run(self, task: str) -> TeamResult:
        self.budget.restart()
        self.board = []
        for rnd in range(1, self.budget.max_rounds + 1):
            for n in self.experts:
                self.budget.check_time()
                entry = self.team.ask("blackboard", n, f"Problem: {task}\nAdd what your expertise contributes "
                                                       f"next. Do not repeat the board.\n{self._render()}")
                self.board.append({"agent": n, "entry": entry})
            decision = self.team.ask("blackboard", self.controller,
                                     f"Problem: {task}\nIf the board solves the problem, answer 'DONE' on the "
                                     f"first line followed by the final solution. Otherwise answer 'CONTINUE' and "
                                     f"what is missing.\n{self._render()}")
            first, _, rest = decision.strip().partition("\n")
            if first.strip().upper().startswith("DONE"):
                return TeamResult(rest.strip() or first.strip()[4:].strip(), self.pattern, rounds=rnd)
        return TeamResult(self._render(), self.pattern, rounds=self.budget.max_rounds, stopped_by_budget=True)


# ---------------------------------------------------------------------------
class HandoffTeam(_Pattern):
    """Decentralised: the active agent can transfer control to a peer."""
    pattern = "handoff"

    def __init__(self, team: Team, entry: str, budget: Optional[Budget] = None):
        super().__init__(team, budget)
        team.agent(entry)
        self.entry = entry
        self._pending: Optional[Dict[str, str]] = None
        for name, spec in team.specs.items():
            peers = [n for n in team.specs if n != name]
            roster = "\n".join(f"- {n}: {team.specs[n].role}" for n in peers)
            hs = AgentSpec(
                name=spec.name, role=spec.role, llm=spec.llm, max_iterations=spec.max_iterations,
                instructions=(spec.instructions + "\n" if spec.instructions else "")
                + "If a peer fits the request better, call 'handoff' and then stop with a short Final Answer. "
                  "Otherwise solve it yourself.\nPeers:\n" + roster,
                allowed_tools=list(spec.allowed_tools or []) + ["handoff"],
            )
            team.agents[name] = team._build(hs, team.tool_registry.overlay([self._handoff_tool(name, peers)]))

    def _handoff_tool(self, owner: str, peers: List[str]) -> ToolDefinition:
        def handoff(to: str, reason: str, context: str = "") -> str:
            if to not in peers:
                return f"Unknown peer '{to}'. Peers: {', '.join(peers)}"
            self._pending = {"from": owner, "to": to, "reason": reason, "context": context}
            return f"Handoff to {to} registered. End your turn now with a short Final Answer."

        return ToolDefinition(
            name="handoff",
            description="Transfer the conversation to a better-suited peer agent.",
            parameters={"type": "object", "properties": {
                "to": {"type": "string", "enum": peers, "description": "Peer agent"},
                "reason": {"type": "string", "description": "Why the peer fits better"},
                "context": {"type": "string", "description": "What the peer needs to know"}},
                "required": ["to", "reason"], "additionalProperties": False},
            func=handoff, risk="safe", source="multiagent",
        )

    def run(self, task: str) -> TeamResult:
        self.budget.restart()
        active, prompt, path = self.entry, task, [self.entry]
        answer = ""
        for rnd in range(1, self.budget.max_rounds + 1):
            self.budget.check_time()
            self._pending = None
            answer = self.team.ask("user" if rnd == 1 else path[-2], active, prompt)
            if not self._pending:
                return TeamResult(answer, self.pattern, rounds=rnd, details={"path": " -> ".join(path)})
            h = self._pending
            self.team.transcript.add(h["from"], h["to"], json.dumps(h, ensure_ascii=False), "handoff")
            active = h["to"]
            path.append(active)
            prompt = (f"User request: {task}\nHanded over by {h['from']} (reason: {h['reason']}).\n"
                      + (as_data(h["from"], h["context"], "handoff_context") if h.get("context") else ""))
        return TeamResult(answer, self.pattern, rounds=self.budget.max_rounds,
                          details={"path": " -> ".join(path)}, stopped_by_budget=True)


PATTERNS = {
    "supervisor": SupervisorTeam, "sequential": SequentialTeam, "parallel": ParallelTeam,
    "review": ReviewLoop, "debate": DebateTeam, "blackboard": BlackboardTeam, "handoff": HandoffTeam,
}

__all__ = [
    "TeamResult", "SupervisorTeam", "SequentialTeam", "ParallelTeam", "ReviewLoop", "DebateTeam",
    "BlackboardTeam", "HandoffTeam", "PATTERNS", "APPROVED",
]
