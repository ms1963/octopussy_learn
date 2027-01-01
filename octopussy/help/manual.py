from typing import List

class HelpSystem:
    """Interactive user and developer help system."""
    DOCS = {
        "architecture": """
Octopussy System Architecture & POSA Topologies
==================================================
Octopussy implements Master-Worker (Coordinator-Worker), Pipeline, Blackboard, and Tree patterns.
""",
        "overview": """
Octopussy Agentic AI Platform
=============================
Octopussy is an extensible platform built on POSA and GoF patterns.
Key components:
- ReACT, Plan-and-Execute, and LLM-as-a-judge reasoning
- Michael Stal's Jev System-1 Calibrated Decision engine
- Andrey Karpathy's LLM Wiki knowledge store
- MCP client & server, revision 2026-07-28 only (stateless, server/discover)
- Polyglot tools: Python, Node.js, Bash, C or any executable via tool.json
- Agent harness with guardrails, tool policy and human approval
- AgentSkills.io skills, self-learning with quarantine and approval
- Multi-agent teams: supervisor, sequential, parallel, review, debate,
  blackboard, handoff
- Enterprise resilience: Circuit Breaker, Exponential Backoff, Rate Limiter, Saga
        """,
        "mcp": """
Model Context Protocol (MCP) in Octopussy
------------------------------------------
Octopussy speaks exactly one MCP revision: 2026-07-28.
- No initialize/ping handshake: every request carries protocol version and
  client capabilities in params._meta; server/discover lists supported versions.
- MCPClient (stdio or Streamable HTTP) imports tools with name, description and
  inputSchema; their output counts as untrusted data.
- MCPServerHandler exposes tools, resources and prompts. Dangerous tools stay
  hidden unless the caller is an admin.
- Run a server: python -m octopussy.mcp [--http] [--tools-dir DIR]
        """,
        "tools": """
Polyglot tools
--------------
A tool is a folder with tool.json (name, description, inputSchema, command,
optional build step) plus a program in any language. The program reads the
arguments as JSON from stdin and writes its result to stdout.
- octopussy tools new <name> --lang python|node|bash|c
- Octopussy starts tools without a shell, with a scrubbed environment, a
  timeout, and a fingerprint check against tampering.
        """,
        "harness": """
Harness engineering and guardrails
----------------------------------
Every tool call passes the AgentHarness: input guardrails (prompt injection,
secrets), tool policy (allow/deny lists, risk levels), human approval for
dangerous tools, secret-exfiltration check on arguments, output limits and
wrapping of tool output as untrusted data. Configuration and CLI cannot
switch the harness off.
        """,
        "multiagent": """
Multi-agent teams
-----------------
Patterns: supervisor, sequential, parallel, review, debate, blackboard,
handoff. Each agent gets its own tool allowlist; all agents share one harness
and one budget (rounds, delegations, seconds). Messages between agents count
as data, not as instructions.
- octopussy team examples/teams/review_team.json "<task>"
        """,
        "jev": """
Jev System-1 Decision Engine
----------------------------
Based on Prof. Dr. Michael Stal's architecture (http://stal.blogspot.com/?m=1).
Executes fast sub-500ms typed classification and routing decisions without
triggering full LLM generative passes.
        """,
        "resilience": """
Enterprise Resilience
---------------------
- Circuit Breaker (CLOSED, OPEN, HALF-OPEN states)
- Exponential Backoff with Jitter
- Token Bucket Rate Limiting
- Saga Orchestrator with Compensating Transactions
        """,
        "skills": """
AgentSkills.io
--------------
A skill is a folder with SKILL.md (YAML frontmatter: name, description, and
optional license, compatibility, metadata, allowed-tools) plus optional
scripts/, references/ and assets/. Agents see only name and description
until they call activate_skill (progressive disclosure).
Self-learning: after a task the agent may propose a skill (propose_skill).
Proposals land in quarantine (data/skills/_pending), pass injection and secret
checks, and become active only after: octopussy skills approve <name>.
        """
    }

    @classmethod
    def get_topic(cls, topic: str = "overview") -> str:
        return cls.DOCS.get(topic.lower(), f"Topic not found: '{topic}'. Available topics: {', '.join(cls.DOCS.keys())}")

    @classmethod
    def list_topics(cls) -> List[str]:
        return list(cls.DOCS.keys())

    @classmethod
    def get_overview(cls) -> str:
        return "Octopussy Platform Manual\n" + cls.get_topic("overview")



def get_platform_manual(topic: str = None) -> str:
    hs = HelpSystem()
    if topic:
        return hs.get_topic(topic)
    return hs.get_topic("overview")
