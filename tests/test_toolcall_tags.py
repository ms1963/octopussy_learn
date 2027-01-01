"""Tool calls written as tags by models trained on their own tool format (e.g. muse-glimmer)."""

import unittest

from octopussy.agents.react import ReACTAgent
from octopussy.agents.toolcall import action_precedes_final, parse_action, strip_thinking
from octopussy.llm.base import BaseLLMProvider, LLMResponse
from octopussy.llm.ollama import OllamaProvider
from octopussy.tools.base import tool
from octopussy.tools.registry import ToolRegistry


class TagParsingTest(unittest.TestCase):
    def check(self, text, name, args):
        call = parse_action(text)
        self.assertIsNotNone(call, text)
        self.assertEqual(call.name, name)
        self.assertEqual(call.arguments, args)

    def test_user_reported_strings(self):
        # Exactly as reported, with typographic quotes.
        self.check("<tool-name=\u201ccalculator\u201d>(\u201cexpression\u201d: \u201c5*7\u201d)</tool>",
                   "calculator", {"expression": "5*7"})
        self.check("<tool name=\u201cllm_generate\u201d>(\u201cprompt\u201c:\u201cTell me a story\u201c)/</tool>",
                   "llm_generate", {"prompt": "Tell me a story"})

    def test_tag_variants(self):
        for text in (
            '<tool-name="calculator">("expression": "5*7")</tool>',
            '<tool name="calculator">{"expression": "5*7"}</tool>',
            '<tool_call>{"name": "calculator", "arguments": {"expression": "5*7"}}</tool_call>',
            '<tool_call>{"type": "function", "function": {"name": "calculator", "arguments": {"expression": "5*7"}}}</tool_call>',
            '<function=calculator>{"expression": "5*7"}</function>',
            '<invoke name="calculator"><parameter name="expression">5*7</parameter></invoke>',
            '<tool>calculator(expression="5*7")</tool>',
            'Thought: use the tool\n<tool name="calculator">{"expression": "5*7"}</tool>',
            'Action: <tool name="calculator">{"expression": "5*7"}</tool>',
            '<think>5 times 7, use the calculator</think>\n<tool name="calculator">{"expression": "5*7"}</tool>',
        ):
            self.check(text, "calculator", {"expression": "5*7"})

    def test_self_closing_and_content_quotes_kept(self):
        self.check('<tool name="get_time"/>', "get_time", {})
        call = parse_action('<tool name="write_file">{"path": "a.txt", "content": "\u201eHallo\u201c"}</tool>')
        self.assertEqual(call.arguments["content"], "\u201eHallo\u201c")

    def test_plain_text_and_html_are_not_calls(self):
        self.assertIsNone(parse_action("Once upon a time a fox found a <b>tool</b> in the forest."))
        self.assertFalse(action_precedes_final("Thought: done\nFinal Answer: <tool> is a word"))
        self.assertTrue(action_precedes_final('<tool name="c">{}</tool>\nFinal Answer: x'))

    def test_existing_action_formats_still_work(self):
        self.check('Action: {"tool": "calculator", "arguments": {"expression": "1+1"}}',
                   "calculator", {"expression": "1+1"})
        self.check("Action: calculator(expression='max(1, 2) * (3 + 4)')",
                   "calculator", {"expression": "max(1, 2) * (3 + 4)"})

    def test_strip_thinking(self):
        self.assertEqual(strip_thinking("<think>a</think>Final Answer: 35").strip(), "Final Answer: 35")
        self.assertEqual(strip_thinking("<think>unfinished"), "")

    def test_native_ollama_tool_calls(self):
        msg = {"content": "", "tool_calls": [{"function": {"name": "calculator", "arguments": {"expression": "5*7"}}}]}
        self.check(OllamaProvider.tool_calls_as_action(msg), "calculator", {"expression": "5*7"})
        self.assertEqual(OllamaProvider.tool_calls_as_action({"content": "hi"}), "")


class ScriptedLLM(BaseLLMProvider):
    """Test double: replays fixed model outputs (tests only)."""

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    def get_model_name(self):
        return "scripted"

    def generate(self, messages, **kwargs):
        self.prompts.append(messages)
        return LLMResponse(content=self.outputs.pop(0), model="scripted", provider="test")

    def generate_stream(self, messages, **kwargs):
        yield self.generate(messages).content


@tool(name="calculator", description="Evaluate arithmetic", params={"expression": "Expression"})
def _calc(expression: str) -> str:
    a, b = expression.split("*")
    return str(int(a) * int(b))


@tool(name="llm_generate", description="nested", params={"prompt": "Prompt"})
def _nested(prompt: str) -> str:
    raise AssertionError("llm_generate must not run for an agent that did not allow it")


class AgentExecutesTagsTest(unittest.TestCase):
    def registry(self):
        reg = ToolRegistry()
        reg.register(_calc)
        reg.register(_nested)
        return reg

    def test_tag_call_is_executed(self):
        llm = ScriptedLLM(["<tool-name=\u201ccalculator\u201d>(\u201cexpression\u201d: \u201c5*7\u201d)</tool>",
                           "Final Answer: 35"])
        agent = ReACTAgent("t", llm, self.registry())
        self.assertEqual(agent.run("What is 5 times 7?"), "35")
        self.assertIn("35", llm.prompts[1][-1].content)  # observation with the tool result

    def test_llm_generate_hidden_and_redirected(self):
        llm = ScriptedLLM(['<tool name="llm_generate">("prompt": "a story")/</tool>',
                           "Final Answer: Once upon a time ..."])
        agent = ReACTAgent("t", llm, self.registry())
        self.assertEqual(agent.run("Tell me a story"), "Once upon a time ...")
        system = llm.prompts[0][0].content
        self.assertNotIn('"llm_generate"', system)
        self.assertIn("not available", llm.prompts[1][-1].content)

    def test_llm_generate_visible_when_allowed(self):
        agent = ReACTAgent("t", ScriptedLLM(["Final Answer: ok"]), self.registry(),
                           allowed_tools=["calculator", "llm_generate"])
        agent.run("x")
        self.assertIn("llm_generate", agent.last_executor.visible_tools())

    def test_story_without_markers_is_the_answer(self):
        agent = ReACTAgent("t", ScriptedLLM(["<think>plan</think>Once upon a time there was a fox."]), self.registry())
        self.assertEqual(agent.run("Tell me a story"), "Once upon a time there was a fox.")


if __name__ == "__main__":
    unittest.main()
