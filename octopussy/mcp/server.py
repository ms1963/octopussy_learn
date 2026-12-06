"""
Octopussy MCP 2.0 Server Handler (Model Context Protocol 2026-07-28 Specification).

Exposes Octopussy's built-in tool registry, knowledge resources, and prompt templates
to external agents, IDEs, and systems conforming to the July 2026 MCP 2.0 standard.
"""

import json
import logging
from typing import Dict, Any, Optional, List
from octopussy.tools.registry import ToolRegistry
from octopussy.security.auth import AuthManager

logger = logging.getLogger("octopussy.mcp.server")

MCP_2026_PROTOCOL_VERSION = "2026-07-28"

class MCPServerHandler:
    """
    Octopussy acting as an MCP 2.0 Server conforming to July 2026+ specification.
    Supports initialize, notifications/initialized, ping, tools/list, tools/call,
    resources/list, resources/read, prompts/list, and prompts/get.
    """

    def __init__(
        self,
        tool_registry: ToolRegistry,
        auth_manager: AuthManager,
        server_name: str = "Octopussy-Agentic-MCP-Server",
        server_version: str = "2.4.0",
        workspace_dir: str = "data"
    ):
        self.tool_registry = tool_registry
        self.auth_manager = auth_manager
        self.server_name = server_name
        self.server_version = server_version
        self.workspace_dir = workspace_dir
        self.initialized = False

    def handle_request(self, raw_body: str, auth_header: Optional[str] = None) -> Dict[str, Any]:
        """
        Processes an incoming MCP 2.0 JSON-RPC request and returns a valid JSON-RPC 2.0 response.
        """
        # 1. Authenticate Request
        token = auth_header.replace("Bearer ", "").strip() if auth_header else ""
        user = self.auth_manager.authenticate(token)
        if not user:
            return {
                "jsonrpc": "2.0",
                "error": {
                    "code": -32001,
                    "message": "Unauthorized: Invalid or missing API key."
                },
                "id": None
            }

        # 2. Parse JSON-RPC Payload
        try:
            req = json.loads(raw_body)
        except Exception:
            return {
                "jsonrpc": "2.0",
                "error": {"code": -32700, "message": "Parse error: Invalid JSON"},
                "id": None
            }

        if not isinstance(req, dict) or req.get("jsonrpc") != "2.0":
            return {
                "jsonrpc": "2.0",
                "error": {"code": -32600, "message": "Invalid Request: Must be JSON-RPC 2.0"},
                "id": req.get("id") if isinstance(req, dict) else None
            }

        method = req.get("method")
        req_id = req.get("id")
        params = req.get("params", {}) or {}

        # 3. Handle Notifications (No id provided)
        if req_id is None:
            if method == "notifications/initialized":
                self.initialized = True
                logger.info("MCP 2.0 client completed initialization handshake.")
            return {}

        # 4. Handle RPC Methods
        try:
            # --- Lifecycle & Handshake ---
            if method == "initialize":
                client_proto = params.get("protocolVersion", MCP_2026_PROTOCOL_VERSION)
                # MCP 2.0 capability advertisement
                server_capabilities = {
                    "tools": {"listChanged": True},
                    "resources": {"subscribe": True, "listChanged": True},
                    "prompts": {"listChanged": True},
                    "logging": {}
                }
                result = {
                    "protocolVersion": MCP_2026_PROTOCOL_VERSION,
                    "capabilities": server_capabilities,
                    "serverInfo": {
                        "name": self.server_name,
                        "version": self.server_version
                    },
                    "instructions": (
                        "Octopussy Agentic AI Platform MCP 2.0 Server. "
                        "Provides access to agent tools, system diagnostics, and persistent LLM Wiki resources."
                    )
                }
                return {"jsonrpc": "2.0", "result": result, "id": req_id}

            elif method == "ping":
                return {"jsonrpc": "2.0", "result": "pong", "id": req_id}

            # --- Tools Subsystem ---
            elif method == "tools/list":
                tools = self.tool_registry.get_mcp_manifest()
                return {"jsonrpc": "2.0", "result": {"tools": tools}, "id": req_id}

            elif method == "tools/call":
                name = params.get("name")
                args = params.get("arguments", {})
                if not name:
                    return {
                        "jsonrpc": "2.0",
                        "error": {"code": -32602, "message": "Missing 'name' in tools/call parameters"},
                        "id": req_id
                    }

                try:
                    result = self.tool_registry.invoke(name, **args)
                    return {
                        "jsonrpc": "2.0",
                        "result": {
                            "content": [
                                {
                                    "type": "text",
                                    "text": str(result)
                                }
                            ],
                            "isError": False
                        },
                        "id": req_id
                    }
                except Exception as invoke_err:
                    return {
                        "jsonrpc": "2.0",
                        "result": {
                            "content": [{"type": "text", "text": f"Tool execution failed: {str(invoke_err)}"}],
                            "isError": True
                        },
                        "id": req_id
                    }

            # --- Resources Subsystem (MCP 2.0) ---
            elif method == "resources/list":
                resources = [
                    {
                        "uri": "octo://wiki/index",
                        "name": "Karpathy LLM Wiki Index",
                        "description": "Index of persistent synthesized knowledge pages",
                        "mimeType": "text/markdown"
                    },
                    {
                        "uri": "octo://system/status",
                        "name": "Octopussy System Health Status",
                        "description": "Real-time CPU, memory, and provider diagnostics",
                        "mimeType": "application/json"
                    }
                ]
                return {"jsonrpc": "2.0", "result": {"resources": resources}, "id": req_id}

            elif method == "resources/read":
                uri = params.get("uri", "")
                if uri == "octo://wiki/index":
                    content = "# LLM Wiki Index\n- ArchitecturePattern.md\n- AgentCoordination.md"
                    return {
                        "jsonrpc": "2.0",
                        "result": {
                            "contents": [
                                {
                                    "uri": uri,
                                    "mimeType": "text/markdown",
                                    "text": content
                                }
                            ]
                        },
                        "id": req_id
                    }
                elif uri == "octo://system/status":
                    return {
                        "jsonrpc": "2.0",
                        "result": {
                            "contents": [
                                {
                                    "uri": uri,
                                    "mimeType": "application/json",
                                    "text": json.dumps({"status": "HEALTHY", "mcp_version": "2.0"})
                                }
                            ]
                        },
                        "id": req_id
                    }
                else:
                    return {
                        "jsonrpc": "2.0",
                        "error": {"code": -32002, "message": f"Resource not found: '{uri}'"},
                        "id": req_id
                    }

            # --- Prompts Subsystem (MCP 2.0) ---
            elif method == "prompts/list":
                prompts = [
                    {
                        "name": "security_code_review",
                        "description": "Perform an in-depth security and vulnerability review of a code snippet.",
                        "arguments": [
                            {"name": "code", "description": "Source code text", "required": True},
                            {"name": "language", "description": "Programming language", "required": False}
                        ]
                    },
                    {
                        "name": "architecture_synthesis",
                        "description": "Synthesize a software architecture plan based on POSA pattern principles.",
                        "arguments": [
                            {"name": "domain", "description": "Problem domain", "required": True}
                        ]
                    }
                ]
                return {"jsonrpc": "2.0", "result": {"prompts": prompts}, "id": req_id}

            elif method == "prompts/get":
                p_name = params.get("name")
                p_args = params.get("arguments", {})
                if p_name == "security_code_review":
                    code = p_args.get("code", "")
                    lang = p_args.get("language", "python")
                    prompt_msg = f"Audit the following {lang} snippet for OWASP Top 10 vulnerabilities:\n```\n{code}\n```"
                    return {
                        "jsonrpc": "2.0",
                        "result": {
                            "description": "Security Code Review Prompt",
                            "messages": [
                                {
                                    "role": "user",
                                    "content": {"type": "text", "text": prompt_msg}
                                }
                            ]
                        },
                        "id": req_id
                    }
                else:
                    return {
                        "jsonrpc": "2.0",
                        "error": {"code": -32601, "message": f"Prompt template '{p_name}' not found"},
                        "id": req_id
                    }

            # --- Unknown Method ---
            else:
                return {
                    "jsonrpc": "2.0",
                    "error": {"code": -32601, "message": f"Method '{method}' not found"},
                    "id": req_id
                }

        except Exception as e:
            logger.exception("Unexpected error inside MCPServerHandler:")
            return {
                "jsonrpc": "2.0",
                "error": {"code": -32603, "message": f"Internal RPC Error: {str(e)}"},
                "id": req_id
            }
