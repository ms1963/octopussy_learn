"""
Example plugin: copy this file into plugins/ and restart Octopussy.

A plugin is a plain Python file. Octopussy imports every plugins/*.py at start
(plugins_enabled: true, plugins_dir or OCTOPUSSY_PLUGINS_DIR) and reads three
optional module attributes:

  octopussy_tools      list of @tool functions or BaseTool objects
  octopussy_providers  {"name": BaseLLMProvider subclass}  -> llm.provider: "name"
  octopussy_channels   {"name": BaseChannelAdapter object} -> answered by the listener

Plugin tools run through the same harness as built-in tools: guardrails, risk
levels, RBAC and the tool permissions of the web console apply.
"""

import re

from octopussy.tools.base import tool


@tool(
    name="text_stats",
    description="Count characters, words, sentences and lines of a text.",
    risk="safe",
    params={"text": "The text to analyse"},
)
def text_stats(text: str) -> str:
    words = re.findall(r"\b\w+\b", text)
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    return (f"characters={len(text)} words={len(words)} "
            f"sentences={len(sentences)} lines={len(text.splitlines()) or (1 if text else 0)}")


octopussy_tools = [text_stats]
