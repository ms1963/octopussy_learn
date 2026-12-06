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
- MCP 2.0 Client & Server (2026-07-28 Handshake, Resources, Prompts)
- Multi-agent collaboration: Pipeline, Blackboard, Coordinator-Worker, Tree
- Enterprise resilience: Circuit Breaker, Exponential Backoff, Rate Limiter, Saga
        """,
        "mcp": """
Model Context Protocol (MCP) in Octopussy
------------------------------------------
Octopussy acts as both an MCP Client and Server:
- Use MCPClient to consume external tools from any MCP server.
- MCPServerHandler exposes built-in tools and agent workflows to external systems.
- Conforms to the JSON-RPC 2.0 MCP standard.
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
Skills are defined using YAML schemas with pre/post conditions and instructions.
Agents automatically synthesize new skills via post-task self-reflection.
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
