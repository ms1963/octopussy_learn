import unittest
import os
import json
import sys
from typing import Dict, Any
from octopussy.tools.base import tool, ToolDefinition
from octopussy.tools.registry import ToolRegistry
from octopussy.tools.builtin import create_default_registry

class TestToolsAndMCP(unittest.TestCase):
    def test_builtin_tools(self):
        reg = create_default_registry()
        tools = reg.list_tools()
        self.assertIn("shell_execute", tools)
        self.assertIn("file_write", tools)
        self.assertIn("file_read", tools)
        self.assertIn("file_list", tools)
        self.assertIn("calculator", tools)
        self.assertIn("python_repl", tools)
        self.assertIn("http_request", tools)
        self.assertIn("json_processor", tools)
        self.assertIn("regex_search", tools)
        self.assertIn("system_self_diagnose", tools)

        # Calculator execution
        calc = reg.get("calculator")
        self.assertEqual(calc.func(expression="25 * 4"), "100")
        self.assertIn("Error", calc.func(expression="invalid $$"))
        self.assertIn("Error", calc.func(expression="1 / 0"))

        # Python repl
        repl = reg.get("python_repl")
        self.assertIn("123", repl.func(code="print(123)"))
        self.assertIn("Executed successfully", repl.func(code="x = 10"))
        self.assertIn("Execution Error", repl.func(code="raise ValueError('boom')"))

        # Shell execute
        sh = reg.get("shell_execute")
        self.assertIn("hello", sh.func(command="echo 'hello'"))

        # File list
        fl = reg.get("file_list")
        self.assertIn("Error", fl.func(path="/non_existent_path_xyz"))
        self.assertIn("octopussy", fl.func(path="/workspace/files/personal_files/octopussy"))

        # JSON processor
        jp = reg.get("json_processor")
        json_data = '{"user": {"profile": {"name": "Alice"}}, "roles": ["admin", "dev"]}'
        self.assertEqual(jp.func(json_string=json_data, query_path="user.profile.name"), "Alice")
        self.assertEqual(jp.func(json_string=json_data, query_path="roles.0"), "admin")
        self.assertIn("Error", jp.func(json_string=json_data, query_path="user.missing"))
        self.assertIn("Alice", jp.func(json_string=json_data))
        self.assertIn("JSON Processing Error", jp.func(json_string="not json"))

        # Regex search
        rs = reg.get("regex_search")
        matches = rs.func(pattern=r"\d+", text="Order 4521 has 3 items totaling 99 dollars")
        self.assertIn("4521", matches)
        self.assertEqual(rs.func(pattern=r"\d+", text="no numbers"), "No matches found.")
        self.assertIn("Regex Error", rs.func(pattern=r"[unclosed", text="abc"))

        # HTTP request test (local mock / invalid URL error handling)
        hr = reg.get("http_request")
        self.assertIn("HTTP Request Error", hr.func(url="http://127.0.0.1:99999/invalid"))

        # System self-diagnose tool
        sd = reg.get("system_self_diagnose")
        sd_res = json.loads(sd.func(auto_repair=True))
        self.assertIn(sd_res["overall_status"], ("HEALTHY", "REPAIRED", "DEGRADED"))

        # File IO
        test_path = "/tmp/octopussy_test_tool.txt"
        reg.get("file_write").func(path=test_path, content="Octopussy Tools Verified")
        self.assertEqual(reg.get("file_read").func(path=test_path), "Octopussy Tools Verified")
        self.assertIn("Error", reg.get("file_read").func(path="/non_existent_file.txt"))
        if os.path.exists(test_path):
            os.remove(test_path)

    def test_custom_tool_registration(self):
        reg = ToolRegistry()

        @tool(name="custom_reverse", description="Reverses a string")
        def custom_reverse(text: str) -> str:
            return text[::-1]

        reg.register(custom_reverse)
        self.assertIn("custom_reverse", reg.list_tools())
        self.assertEqual(reg.invoke("custom_reverse", text="hello"), "olleh")
        
        # Test nonexistent tool
        with self.assertRaises(KeyError):
            reg.invoke("non_existent")

        # Test manifest
        manifest = reg.get_mcp_manifest()
        self.assertEqual(len(manifest), 1)
        self.assertEqual(manifest[0]["name"], "custom_reverse")

if __name__ == "__main__":
    unittest.main()
