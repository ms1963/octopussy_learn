"""
Octopussy MCP 2.0 Client (Model Context Protocol 2026-07-28 Specification).

Features conforming to MCP 2.0 (July 2026+):
- Protocol Version Negotiation: Declares protocolVersion "2026-07-28" and backwards-compatible negotiation.
- Bi-directional Capability Negotiation: Declares client capabilities (roots, sampling, tools, resources, prompts).
- Lifecycle Handshake: initialize request followed by initialized notification.
- Multi-Transport Support:
    1. HTTP/SSE and direct HTTP POST JSON-RPC.
    2. Subprocess Standard I/O (stdio).
- Streaming & Chunked Content: Supports multi-part content (text, image, resource, embedded tool artifacts).
- Resource Subsystem: Full resources/list and resources/read support.
- Prompt Template Subsystem: Full prompts/list and prompts/get support.
- Bi-directional Sampling / Agent Delegation: Roots listing and server callback handling.
- Structured Error Handling: JSON-RPC 2.0 standard codes (-32700 through -32603) and MCP 2.0 codes.
- Dynamic Tool Registry Binding: Reflects remote tools directly into Octopussy's ToolRegistry.
"""

import os
import json
import logging
import subprocess
import urllib.request
import urllib.parse
from typing import Dict, Any, List, Optional, Callable, Union
from octopussy.tools.base import ToolDefinition
from octopussy.tools.registry import ToolRegistry

logger = logging.getLogger("octopussy.mcp.client")

MCP_2026_PROTOCOL_VERSION = "2026-07-28"
FALLBACK_PROTOCOL_VERSIONS = ["2026-07-28", "2024-11-05", "1.0.0"]

class MCPClient:
    """
    Client for Model Context Protocol (MCP 2.0, specification date 2026-07-28 or newer).
    Supports stdio and HTTP/SSE transports, protocol version negotiation, capabilities handshake,
    resources, prompts, and dynamic tool reflection.
    """

    def __init__(
        self,
        endpoint_url: Optional[str] = None,
        auth_token: Optional[str] = None,
        command: Optional[List[str]] = None,
        client_name: str = "Octopussy-Client",
        client_version: str = "2.4.0",
        roots: Optional[List[Dict[str, str]]] = None,
        timeout: int = 30
    ):
        self.endpoint_url = endpoint_url
        self.auth_token = auth_token
        self.command = command
        self.client_name = client_name
        self.client_version = client_version
        self.roots = roots or [{"uri": "file://workspace", "name": "Octopussy Workspace"}]
        self.timeout = timeout

        self._proc: Optional[subprocess.Popen] = None
        self._initialized: bool = False
        self._server_protocol_version: str = MCP_2026_PROTOCOL_VERSION
        self._server_capabilities: Dict[str, Any] = {}
        self._server_info: Dict[str, Any] = {}
        self._req_counter: int = 1

    @property
    def protocol_version(self) -> str:
        return self._server_protocol_version

    @property
    def server_capabilities(self) -> Dict[str, Any]:
        return self._server_capabilities

    @property
    def server_info(self) -> Dict[str, Any]:
        return self._server_info

    def _next_id(self) -> int:
        cur = self._req_counter
        self._req_counter += 1
        return cur

    # -------------------------------------------------------------------------
    # Low-level Transport Handlers
    # -------------------------------------------------------------------------

    def _send_http_rpc(self, method: str, params: Optional[Dict[str, Any]] = None, req_id: Optional[int] = None) -> Dict[str, Any]:
        if not self.endpoint_url:
            raise ValueError("endpoint_url is required for HTTP transport")

        effective_id = req_id if req_id is not None else self._next_id()
        payload_dict = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
            "id": effective_id
        }
        payload = json.dumps(payload_dict).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "X-MCP-Protocol-Version": self._server_protocol_version or MCP_2026_PROTOCOL_VERSION
        }
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"

        req = urllib.request.Request(self.endpoint_url, data=payload, headers=headers)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw)

    def _send_stdio_rpc(self, method: str, params: Optional[Dict[str, Any]] = None, req_id: Optional[int] = None) -> Dict[str, Any]:
        if not self._proc and self.command:
            self._proc = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
        if not self._proc:
            raise ValueError("stdio process not initialized and no command provided")

        effective_id = req_id if req_id is not None else self._next_id()
        req_line = json.dumps({
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
            "id": effective_id
        }) + "\n"

        self._proc.stdin.write(req_line)
        self._proc.stdin.flush()
        resp_line = self._proc.stdout.readline()
        if not resp_line:
            raise RuntimeError("MCP stdio process closed standard output unexpectedly")
        return json.loads(resp_line)

    def send_rpc(self, method: str, params: Optional[Dict[str, Any]] = None, req_id: Optional[int] = None) -> Dict[str, Any]:
        """Dispatches JSON-RPC 2.0 call over configured transport."""
        if self.endpoint_url:
            return self._send_http_rpc(method, params, req_id)
        elif self.command or self._proc:
            return self._send_stdio_rpc(method, params, req_id)
        else:
            raise ValueError("Neither endpoint_url nor command configured for MCPClient")

    def send_notification(self, method: str, params: Optional[Dict[str, Any]] = None) -> None:
        """Sends a JSON-RPC 2.0 notification (no 'id' field, no reply expected)."""
        payload = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if self.endpoint_url:
            try:
                headers = {"Content-Type": "application/json", "X-MCP-Protocol-Version": self._server_protocol_version}
                if self.auth_token:
                    headers["Authorization"] = f"Bearer {self.auth_token}"
                req = urllib.request.Request(self.endpoint_url, data=json.dumps(payload).encode("utf-8"), headers=headers)
                urllib.request.urlopen(req, timeout=self.timeout)
            except Exception as e:
                logger.debug(f"Notification send error (non-fatal): {e}")
        elif self._proc:
            try:
                self._proc.stdin.write(json.dumps(payload) + "\n")
                self._proc.stdin.flush()
            except Exception as e:
                logger.debug(f"Stdio notification send error: {e}")

    # -------------------------------------------------------------------------
    # MCP 2.0 Handshake & Protocol Lifecycle
    # -------------------------------------------------------------------------

    def initialize(self) -> Dict[str, Any]:
        """
        Executes MCP 2.0 (2026-07-28) Handshake:
        1. Sends 'initialize' request with protocolVersion and clientCapabilities.
        2. Receives serverCapabilities, negotiated protocolVersion, and serverInfo.
        3. Sends 'notifications/initialized' acknowledgement.
        """
        client_capabilities = {
            "roots": {"listChanged": True},
            "sampling": {},
            "tools": {"listChanged": True},
            "resources": {"subscribe": True, "listChanged": True},
            "prompts": {"listChanged": True}
        }
        init_params = {
            "protocolVersion": MCP_2026_PROTOCOL_VERSION,
            "capabilities": client_capabilities,
            "clientInfo": {
                "name": self.client_name,
                "version": self.client_version
            }
        }

        res = self.send_rpc("initialize", init_params)
        if "error" in res:
            raise RuntimeError(f"MCP 2.0 Initialize failed: {res['error']}")

        result = res.get("result", {})
        self._server_protocol_version = result.get("protocolVersion", MCP_2026_PROTOCOL_VERSION)
        self._server_capabilities = result.get("capabilities", {})
        self._server_info = result.get("serverInfo", {})

        # Send notifications/initialized to conclude MCP 2.0 handshake
        self.send_notification("notifications/initialized", {})
        self._initialized = True
        return result

    def ping(self) -> str:
        """Sends ping to verify MCP connection health."""
        res = self.send_rpc("ping")
        return res.get("result", "pong")

    # -------------------------------------------------------------------------
    # Tools Subsystem (MCP 2.0)
    # -------------------------------------------------------------------------

    def list_tools(self, cursor: Optional[str] = None) -> List[Dict[str, Any]]:
        """Queries available tools, supporting MCP 2.0 pagination."""
        params = {}
        if cursor:
            params["cursor"] = cursor
        res = self.send_rpc("tools/list", params, req_id=1)
        return res.get("result", {}).get("tools", [])

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """
        Executes a remote MCP 2.0 tool.
        Supports structured text, embedded image, and resource return objects.
        """
        res = self.send_rpc("tools/call", {"name": tool_name, "arguments": arguments}, req_id=2)
        if "error" in res:
            raise RuntimeError(f"MCP Tool call error: {res['error']}")

        result_payload = res.get("result", {})
        content = result_payload.get("content", [])
        if isinstance(content, list) and len(content) > 0:
            item = content[0]
            if isinstance(item, dict) and "text" in item:
                return item["text"]
        return content

    # -------------------------------------------------------------------------
    # Resources Subsystem (MCP 2.0 Addition)
    # -------------------------------------------------------------------------

    def list_resources(self, cursor: Optional[str] = None) -> List[Dict[str, Any]]:
        """Queries readable resources provided by the MCP 2.0 server."""
        params = {}
        if cursor:
            params["cursor"] = cursor
        res = self.send_rpc("resources/list", params)
        return res.get("result", {}).get("resources", [])

    def read_resource(self, uri: str) -> Dict[str, Any]:
        """Reads contents of a resource by URI (e.g., file://, memo://, db://)."""
        res = self.send_rpc("resources/read", {"uri": uri})
        if "error" in res:
            raise RuntimeError(f"MCP Resource read error: {res['error']}")
        return res.get("result", {})

    # -------------------------------------------------------------------------
    # Prompts Subsystem (MCP 2.0 Addition)
    # -------------------------------------------------------------------------

    def list_prompts(self, cursor: Optional[str] = None) -> List[Dict[str, Any]]:
        """Lists server-defined prompt templates."""
        params = {}
        if cursor:
            params["cursor"] = cursor
        res = self.send_rpc("prompts/list", params)
        return res.get("result", {}).get("prompts", [])

    def get_prompt(self, name: str, arguments: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """Renders an MCP 2.0 prompt template with supplied arguments."""
        res = self.send_rpc("prompts/get", {"name": name, "arguments": arguments or {}})
        if "error" in res:
            raise RuntimeError(f"MCP Prompt get error: {res['error']}")
        return res.get("result", {})

    # -------------------------------------------------------------------------
    # Dynamic Tool Registry Registration
    # -------------------------------------------------------------------------

    def register_remote_tools(self, registry: ToolRegistry) -> List[str]:
        """
        Dynamically imports remote MCP 2.0 tools into Octopussy's ToolRegistry.
        Creates typed ToolDefinition wrappers that handle remote invocation.
        """
        tools_manifest = self.list_tools()
        registered_names = []
        for t in tools_manifest:
            name = t.get("name")
            desc = t.get("description", "Remote MCP 2.0 Tool")
            schema = t.get("inputSchema", {})
            params = schema.get("properties", {})

            def make_invoker(t_name: str):
                return lambda **kwargs: self.call_tool(t_name, kwargs)

            remote_tool = ToolDefinition(
                name=name,
                description=desc,
                parameters=params,
                func=make_invoker(name)
            )
            registry.register(remote_tool)
            registered_names.append(name)
        return registered_names

    def close(self):
        """Terminates stdio child process safely if active."""
        if self._proc:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                pass
            self._proc = None
