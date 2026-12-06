import unittest
import os
import json
import sys
from typing import Dict, Any
from octopussy.tools.base import tool, ToolDefinition
from octopussy.tools.registry import ToolRegistry
from octopussy.tools.builtin import create_default_registry
from octopussy.mcp.server import MCPServerHandler, MCP_2026_PROTOCOL_VERSION
from octopussy.mcp.client import MCPClient
from octopussy.security.auth import AuthManager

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
        self.assertIn(sd_res["overall_status"], ("HEALTHY", "REPAIRED"))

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

    def test_mcp_2026_server_protocol(self):
        """Validates MCP 2.0 (2026-07-28 Spec) Server Handshake, Tools, Resources, and Prompts."""
        reg = create_default_registry()
        auth = AuthManager()
        handler = MCPServerHandler(tool_registry=reg, auth_manager=auth)

        # Unauthorized request
        unauth_resp = handler.handle_request('{"jsonrpc": "2.0", "id": 1, "method": "ping"}', auth_header="")
        self.assertIn("error", unauth_resp)
        self.assertEqual(unauth_resp["error"]["code"], -32001)

        token = "Bearer octo-admin-secret-key-1234"

        # 1. MCP 2.0 Handshake (initialize request)
        init_req = json.dumps({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2026-07-28",
                "capabilities": {"roots": {}, "tools": {}},
                "clientInfo": {"name": "TestRunner", "version": "1.0.0"}
            }
        })
        init_resp = handler.handle_request(init_req, auth_header=token)
        self.assertIn("result", init_resp)
        self.assertEqual(init_resp["result"]["protocolVersion"], "2026-07-28")
        self.assertIn("tools", init_resp["result"]["capabilities"])
        self.assertIn("resources", init_resp["result"]["capabilities"])
        self.assertIn("prompts", init_resp["result"]["capabilities"])

        # 2. Handshake notification: notifications/initialized
        notif_req = json.dumps({
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {}
        })
        notif_resp = handler.handle_request(notif_req, auth_header=token)
        self.assertEqual(notif_resp, {})
        self.assertTrue(handler.initialized)

        # 3. Test ping
        ping_resp = handler.handle_request('{"jsonrpc": "2.0", "id": 2, "method": "ping"}', auth_header=token)
        self.assertEqual(ping_resp["result"], "pong")

        # 4. Test tools/list
        req_list = json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}})
        resp_list = handler.handle_request(req_list, auth_header=token)
        self.assertIn("result", resp_list)
        tool_names = [t["name"] for t in resp_list["result"]["tools"]]
        self.assertIn("calculator", tool_names)

        # 5. Test tools/call (MCP 2.0 returns structured content and isError flag)
        req_call = json.dumps({
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "calculator",
                "arguments": {"expression": "100 / 4"}
            }
        })
        resp_call = handler.handle_request(req_call, auth_header=token)
        self.assertEqual(resp_call["result"]["content"][0]["text"], "25.0")
        self.assertFalse(resp_call["result"]["isError"])

        # 6. Test resources/list (MCP 2.0 Subsystem)
        res_list_req = json.dumps({"jsonrpc": "2.0", "id": 5, "method": "resources/list"})
        res_list_resp = handler.handle_request(res_list_req, auth_header=token)
        self.assertIn("resources", res_list_resp["result"])
        resource_uris = [r["uri"] for r in res_list_resp["result"]["resources"]]
        self.assertIn("octo://wiki/index", resource_uris)

        # 7. Test resources/read (MCP 2.0 Subsystem)
        res_read_req = json.dumps({"jsonrpc": "2.0", "id": 6, "method": "resources/read", "params": {"uri": "octo://wiki/index"}})
        res_read_resp = handler.handle_request(res_read_req, auth_header=token)
        self.assertIn("contents", res_read_resp["result"])
        self.assertIn("LLM Wiki Index", res_read_resp["result"]["contents"][0]["text"])

        # 8. Test prompts/list (MCP 2.0 Subsystem)
        prompt_list_req = json.dumps({"jsonrpc": "2.0", "id": 7, "method": "prompts/list"})
        prompt_list_resp = handler.handle_request(prompt_list_req, auth_header=token)
        self.assertIn("prompts", prompt_list_resp["result"])
        prompt_names = [p["name"] for p in prompt_list_resp["result"]["prompts"]]
        self.assertIn("security_code_review", prompt_names)

        # 9. Test prompts/get (MCP 2.0 Subsystem)
        prompt_get_req = json.dumps({
            "jsonrpc": "2.0",
            "id": 8,
            "method": "prompts/get",
            "params": {
                "name": "security_code_review",
                "arguments": {"code": "eval(user_input)", "language": "python"}
            }
        })
        prompt_get_resp = handler.handle_request(prompt_get_req, auth_header=token)
        self.assertIn("messages", prompt_get_resp["result"])
        self.assertIn("OWASP Top 10", prompt_get_resp["result"]["messages"][0]["content"]["text"])

        # 10. Test unknown method
        unknown_resp = handler.handle_request('{"jsonrpc": "2.0", "id": 9, "method": "unknown_method"}', auth_header=token)
        self.assertIn("error", unknown_resp)
        self.assertEqual(unknown_resp["error"]["code"], -32601)

        # 11. Test malformed JSON
        malformed_resp = handler.handle_request('invalid json', auth_header=token)
        self.assertIn("error", malformed_resp)
        self.assertEqual(malformed_resp["error"]["code"], -32700)

    def test_mcp_2026_client_protocol_handshake_and_features(self):
        """Tests MCP 2.0 Client Handshake, Dynamic Registration, Resources, and Prompts."""
        class MockMCP2026Client(MCPClient):
            def send_rpc(self, method: str, params=None, req_id=None):
                if method == "initialize":
                    return {
                        "jsonrpc": "2.0",
                        "result": {
                            "protocolVersion": "2026-07-28",
                            "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                            "serverInfo": {"name": "MockServer", "version": "2.0.0"}
                        },
                        "id": req_id or 1
                    }
                elif method == "ping":
                    return {"jsonrpc": "2.0", "result": "pong", "id": req_id or 1}
                elif method == "tools/list":
                    return {
                        "jsonrpc": "2.0",
                        "result": {
                            "tools": [
                                {
                                    "name": "remote_weather",
                                    "description": "Fetch weather",
                                    "inputSchema": {"type": "object", "properties": {"city": {"type": "string"}}}
                                }
                            ]
                        },
                        "id": req_id or 1
                    }
                elif method == "tools/call":
                    city = (params or {}).get("arguments", {}).get("city", "Unknown")
                    return {
                        "jsonrpc": "2.0",
                        "result": {
                            "content": [{"type": "text", "text": f"Sunny 22C in {city}"}],
                            "isError": False
                        },
                        "id": req_id or 2
                    }
                elif method == "resources/list":
                    return {
                        "jsonrpc": "2.0",
                        "result": {"resources": [{"uri": "mock://data/1", "name": "Mock Resource"}]},
                        "id": req_id or 3
                    }
                elif method == "resources/read":
                    return {
                        "jsonrpc": "2.0",
                        "result": {"contents": [{"uri": (params or {}).get("uri"), "text": "Mock Resource Content"}]},
                        "id": req_id or 4
                    }
                elif method == "prompts/list":
                    return {
                        "jsonrpc": "2.0",
                        "result": {"prompts": [{"name": "mock_prompt", "description": "Mock Prompt Template"}]},
                        "id": req_id or 5
                    }
                elif method == "prompts/get":
                    return {
                        "jsonrpc": "2.0",
                        "result": {"messages": [{"role": "user", "content": {"text": "Rendered prompt content"}}]},
                        "id": req_id or 6
                    }
                return {"jsonrpc": "2.0", "result": None, "id": req_id or 1}

        mock_client = MockMCP2026Client(endpoint_url="http://mock-mcp-2026-server")
        
        # Test Initialize Handshake
        init_data = mock_client.initialize()
        self.assertEqual(init_data["protocolVersion"], "2026-07-28")
        self.assertEqual(mock_client.protocol_version, "2026-07-28")
        self.assertEqual(mock_client.ping(), "pong")

        # Test Tools
        tools = mock_client.list_tools()
        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0]["name"], "remote_weather")

        # Register remote tools into local registry
        reg = ToolRegistry()
        reg_names = mock_client.register_remote_tools(reg)
        self.assertIn("remote_weather", reg_names)
        self.assertIn("remote_weather", reg.list_tools())
        res = reg.invoke("remote_weather", city="Berlin")
        self.assertEqual(res, "Sunny 22C in Berlin")

        # Test Resources Subsystem
        res_list = mock_client.list_resources()
        self.assertEqual(len(res_list), 1)
        self.assertEqual(res_list[0]["uri"], "mock://data/1")
        res_data = mock_client.read_resource("mock://data/1")
        self.assertEqual(res_data["contents"][0]["text"], "Mock Resource Content")

        # Test Prompts Subsystem
        p_list = mock_client.list_prompts()
        self.assertEqual(len(p_list), 1)
        self.assertEqual(p_list[0]["name"], "mock_prompt")
        prompt_content = mock_client.get_prompt("mock_prompt", {"arg": "val"})
        self.assertIn("Rendered prompt content", prompt_content["messages"][0]["content"]["text"])

if __name__ == "__main__":
    unittest.main()
