"""
Octopussy as an MCP client, protocol revision 2026-07-28 only.

- stateless: no ``initialize`` handshake, no ``ping``, no session; every
  request carries ``params._meta`` (protocol version, client capabilities,
  client info); ``server/discover`` checks that the server speaks 2026-07-28;
- transports: Streamable HTTP (JSON or SSE responses, ``MCP-Protocol-Version``,
  ``Mcp-Method`` and ``Mcp-Name`` headers) and stdio (newline-delimited);
- ``input_required`` results (multi round trip) are answered for
  ``roots/list`` and, when callbacks are given, ``elicitation/create`` and
  ``sampling/createMessage``; anything else is refused;
- pagination over ``nextCursor`` for all list methods;
- ``register_remote_tools`` imports remote tools with name, description and
  full ``inputSchema`` into a ToolRegistry. Remote tools never shadow local
  tools, their output counts as untrusted, their risk follows the annotations.
"""

import json
import logging
import os
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Iterator, List, Optional

from octopussy.mcp import protocol as P
from octopussy.mcp.protocol import MCPError
from octopussy.tools.base import ToolDefinition
from octopussy.tools.registry import ToolRegistry

logger = logging.getLogger("octopussy.mcp.client")

MCP_2026_PROTOCOL_VERSION = P.PROTOCOL_VERSION  # backwards-compatible name
MAX_INPUT_ROUNDS = 8
MAX_PAGES = 50
MAX_DESCRIPTION_CHARS = 2000
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TOOL_NAME = re.compile(r"^[A-Za-z0-9_\-\.]{1,128}$")

ElicitHandler = Callable[[Dict[str, Any]], Dict[str, Any]]
SamplingHandler = Callable[[Dict[str, Any]], Dict[str, Any]]


def _clean_text(text: Any, limit: int = MAX_DESCRIPTION_CHARS) -> str:
    """Remote descriptions are untrusted: strip control characters, cap length."""
    s = _CTRL.sub("", str(text or ""))
    return s if len(s) <= limit else s[:limit] + " [...]"


def _iter_sse(stream) -> Iterator[Dict[str, Any]]:
    """JSON payloads of the ``data:`` events of a text/event-stream body."""
    data_lines: List[str] = []
    for raw in stream:
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        if not line:
            if data_lines:
                try:
                    yield json.loads("\n".join(data_lines))
                except ValueError:
                    logger.debug("ignoring non-JSON SSE event")
                data_lines = []
            continue
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip(" "))
    if data_lines:
        try:
            yield json.loads("\n".join(data_lines))
        except ValueError:
            pass


class MCPClient:
    """Client for MCP servers that speak revision 2026-07-28."""

    def __init__(
        self,
        endpoint_url: Optional[str] = None,
        auth_token: Optional[str] = None,
        command: Optional[List[str]] = None,
        client_name: str = "octopussy",
        client_version: Optional[str] = None,
        roots: Optional[List[Dict[str, str]]] = None,
        timeout: int = 30,
        env: Optional[Dict[str, str]] = None,
        elicitation_handler: Optional[ElicitHandler] = None,
        sampling_handler: Optional[SamplingHandler] = None,
        server_name: Optional[str] = None,
        cwd: Optional[str] = None,
    ):
        if not endpoint_url and not command:
            raise ValueError("MCPClient needs endpoint_url (Streamable HTTP) or command (stdio)")
        if endpoint_url and not endpoint_url.lower().startswith(("http://", "https://")):
            raise ValueError("endpoint_url must be an http(s) URL")
        if client_version is None:
            from octopussy import __version__ as client_version
        self.endpoint_url = endpoint_url
        self.auth_token = auth_token
        self.command = list(command) if command else None
        self.client_name = client_name
        self.client_version = client_version
        self.roots = roots if roots is not None else []
        self.timeout = timeout
        self.env = dict(env or {})
        self.cwd = cwd
        self.elicitation_handler = elicitation_handler
        self.sampling_handler = sampling_handler
        self.server_name = server_name or (urlparse_host(endpoint_url) if endpoint_url else
                                           os.path.basename(self.command[0]))
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._req_counter = 0
        self.discover_result: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------
    @property
    def protocol_version(self) -> str:
        return P.PROTOCOL_VERSION

    @property
    def server_capabilities(self) -> Dict[str, Any]:
        return (self.discover_result or {}).get("capabilities", {})

    @property
    def server_info(self) -> Dict[str, Any]:
        return ((self.discover_result or {}).get("_meta") or {}).get(P.META_SERVER_INFO, {})

    @property
    def instructions(self) -> Optional[str]:
        text = (self.discover_result or {}).get("instructions")
        return _clean_text(text) if text else None

    def client_capabilities(self) -> Dict[str, Any]:
        caps: Dict[str, Any] = {"roots": {}}
        if self.elicitation_handler:
            caps["elicitation"] = {"form": {}}
        if self.sampling_handler:
            caps["sampling"] = {}
        return caps

    def _next_id(self) -> int:
        with self._lock:
            self._req_counter += 1
            return self._req_counter

    # ------------------------------------------------------------------
    # Transports: one request in, one response (dict) out
    # ------------------------------------------------------------------
    def _post_http(self, body: Dict[str, Any]) -> Dict[str, Any]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            **P.request_headers(body["method"], body["params"]),
        }
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        req = urllib.request.Request(self.endpoint_url, data=json.dumps(body).encode("utf-8"),
                                     headers=headers, method="POST")
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            # MCP errors come with 4xx status codes and a JSON-RPC body.
            try:
                return json.loads(e.read().decode("utf-8"))
            except ValueError:
                raise MCPError(P.INTERNAL_ERROR, f"HTTP {e.code} from MCP server") from None
        with resp:
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype == "text/event-stream":
                for msg in _iter_sse(resp):
                    if msg.get("id") == body["id"] and ("result" in msg or "error" in msg):
                        return msg
                raise MCPError(P.INTERNAL_ERROR, "SSE stream ended without a response")
            raw = resp.read()
            if not raw:
                raise MCPError(P.INTERNAL_ERROR, f"empty HTTP response (status {resp.status})")
            return json.loads(raw.decode("utf-8"))

    def _ensure_proc(self) -> subprocess.Popen:
        if self._proc is None or self._proc.poll() is not None:
            env = {**os.environ, **self.env}
            self._proc = subprocess.Popen(
                _portable_command(self.command), cwd=self.cwd or None, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env, bufsize=1,
            )
        return self._proc

    def _send_stdio(self, body: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            proc = self._ensure_proc()
            proc.stdin.write(json.dumps(body, separators=(",", ":")) + "\n")
            proc.stdin.flush()
            while True:
                line = proc.stdout.readline()
                if not line:
                    raise MCPError(P.INTERNAL_ERROR, "MCP stdio server closed its output")
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except ValueError:
                    logger.debug("ignoring non-JSON stdio line")
                    continue
                if isinstance(msg, dict) and msg.get("id") == body["id"]:
                    return msg
                # notifications (logging, progress) are skipped

    def send_rpc(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Send one request with ``_meta`` and return the raw JSON-RPC response."""
        params = dict(params or {})
        meta = dict(params.get("_meta") or {})
        meta.update(P.request_meta(self.client_name, self.client_version, self.client_capabilities()))
        params["_meta"] = meta
        body = {"jsonrpc": "2.0", "id": self._next_id(), "method": method, "params": params}
        return self._post_http(body) if self.endpoint_url else self._send_stdio(body)

    def request(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Send a request, answer ``input_required`` rounds, return the final result."""
        params = dict(params or {})
        for _ in range(MAX_INPUT_ROUNDS):
            resp = self.send_rpc(method, params)
            if "error" in resp:
                err = resp["error"] or {}
                raise MCPError(err.get("code", P.INTERNAL_ERROR), err.get("message", "error"), err.get("data"))
            result = resp.get("result")
            if not isinstance(result, dict):
                raise MCPError(P.INTERNAL_ERROR, "response without result object")
            rtype = result.get("resultType", "complete")
            if rtype == "complete":
                return result
            if rtype != "input_required":
                raise MCPError(P.INTERNAL_ERROR, f"unknown resultType '{rtype}'")
            params = {k: v for k, v in params.items() if k not in ("inputResponses", "requestState")}
            if result.get("inputRequests"):
                params["inputResponses"] = {
                    key: self._answer_input_request(req) for key, req in result["inputRequests"].items()
                }
            if result.get("requestState") is not None:
                params["requestState"] = result["requestState"]
        raise MCPError(P.INTERNAL_ERROR, f"server asked for input more than {MAX_INPUT_ROUNDS} times")

    def _answer_input_request(self, req: Dict[str, Any]) -> Dict[str, Any]:
        method = req.get("method")
        if method == "roots/list":
            return {"roots": list(self.roots)}
        if method == "elicitation/create":
            if self.elicitation_handler is None:
                return {"action": "decline"}
            return self.elicitation_handler(req.get("params") or {})
        if method == "sampling/createMessage" and self.sampling_handler is not None:
            return self.sampling_handler(req.get("params") or {})
        raise MCPError(P.MISSING_REQUIRED_CLIENT_CAPABILITY, f"client does not support input request '{method}'")

    def _paginate(self, method: str, key: str) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        cursor = None
        for _ in range(MAX_PAGES):
            result = self.request(method, {"cursor": cursor} if cursor else {})
            items.extend(result.get(key) or [])
            cursor = result.get("nextCursor")
            if not cursor:
                return items
        logger.warning("%s: stopped after %d pages", method, MAX_PAGES)
        return items

    # ------------------------------------------------------------------
    # MCP methods
    # ------------------------------------------------------------------
    def discover(self) -> Dict[str, Any]:
        """``server/discover``; fails when the server does not support 2026-07-28."""
        result = self.request("server/discover")
        versions = result.get("supportedVersions") or []
        if P.PROTOCOL_VERSION not in versions:
            raise MCPError(P.UNSUPPORTED_PROTOCOL_VERSION,
                           f"server supports {versions}, Octopussy only speaks {P.PROTOCOL_VERSION}",
                           {"supported": versions, "requested": P.PROTOCOL_VERSION})
        self.discover_result = result
        return result

    def connect(self) -> Dict[str, Any]:
        """Alias for :meth:`discover` (there is no handshake in 2026-07-28)."""
        return self.discover()

    def list_tools(self) -> List[Dict[str, Any]]:
        return self._paginate("tools/list", "tools")

    def call_tool_result(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Full ``tools/call`` result (content, structuredContent, isError)."""
        return self.request("tools/call", {"name": tool_name, "arguments": arguments or {}})

    def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        """
        Call a remote tool. Returns the text content (or structuredContent when
        there is no text). A result with ``isError`` raises RuntimeError so the
        harness reports it as a failed tool call.
        """
        result = self.call_tool_result(tool_name, arguments)
        texts = [c.get("text", "") for c in result.get("content") or []
                 if isinstance(c, dict) and c.get("type") == "text"]
        others = [c for c in result.get("content") or [] if isinstance(c, dict) and c.get("type") != "text"]
        text = "\n".join(texts)
        if others:
            text += ("\n" if text else "") + "\n".join(f"[{c.get('type')} content omitted]" for c in others)
        if result.get("isError"):
            raise RuntimeError(text or "remote tool reported an error")
        if not text and "structuredContent" in result:
            return result["structuredContent"]
        return text

    def list_resources(self) -> List[Dict[str, Any]]:
        return self._paginate("resources/list", "resources")

    def list_resource_templates(self) -> List[Dict[str, Any]]:
        return self._paginate("resources/templates/list", "resourceTemplates")

    def read_resource(self, uri: str) -> Dict[str, Any]:
        return self.request("resources/read", {"uri": uri})

    def list_prompts(self) -> List[Dict[str, Any]]:
        return self._paginate("prompts/list", "prompts")

    def get_prompt(self, name: str, arguments: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        return self.request("prompts/get", {"name": name, "arguments": arguments or {}})

    # ------------------------------------------------------------------
    def tool_definitions(self, prefix: Optional[str] = None) -> List[ToolDefinition]:
        """Remote tools as ToolDefinitions (name, description, inputSchema kept)."""
        defs = []
        for t in self.list_tools():
            name = t.get("name")
            if not isinstance(name, str) or not _TOOL_NAME.match(name):
                logger.warning("MCP server %s: skipping tool with invalid name %r", self.server_name, name)
                continue
            schema = t.get("inputSchema")
            if not isinstance(schema, dict) or schema.get("type") != "object":
                schema = {"type": "object", "properties": {}}
            ann = t.get("annotations") or {}
            risk = "safe" if ann.get("readOnlyHint") else "dangerous" if ann.get("destructiveHint", False) else "moderate"
            local = f"{prefix}{name}" if prefix else name

            def make_invoker(remote_name: str):
                return lambda **kwargs: self.call_tool(remote_name, kwargs)

            defs.append(ToolDefinition(
                name=local,
                description=_clean_text(t.get("description") or f"Tool '{name}' of MCP server {self.server_name}"),
                parameters=schema,
                func=make_invoker(name),
                title=_clean_text(t.get("title"), 200) if t.get("title") else None,
                risk=risk,
                annotations={k: v for k, v in ann.items() if isinstance(v, (bool, str))},
                output_schema=t.get("outputSchema") if isinstance(t.get("outputSchema"), dict) else None,
                untrusted_output=True,
                source=f"mcp:{self.server_name}",
            ))
        return defs

    def register_remote_tools(self, registry: ToolRegistry, prefix: Optional[str] = None,
                              allow_override: bool = False) -> List[str]:
        """
        Import the server's tools into ``registry``. A remote tool never replaces
        a local tool of the same name unless ``allow_override`` is set; use
        ``prefix`` (e.g. ``"github__"``) to avoid clashes.
        """
        names = []
        for t_def in self.tool_definitions(prefix):
            if registry.get(t_def.name) is not None and not allow_override:
                logger.warning("MCP tool '%s' of %s not imported: name already taken", t_def.name, self.server_name)
                continue
            registry.register(t_def)
            names.append(t_def.name)
        return names

    def close(self) -> None:
        if self._proc:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

    def __enter__(self) -> "MCPClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _portable_command(command: List[str]) -> List[str]:
    """'python' / 'python3' as the program means the interpreter running Octopussy (venv, Windows)."""
    if command and command[0] in ("python", "python3") and sys.executable:
        return [sys.executable] + list(command[1:])
    return list(command)


def urlparse_host(url: str) -> str:
    from urllib.parse import urlparse
    return urlparse(url).hostname or "remote"


def client_from_config(server_cfg) -> MCPClient:
    """Build a client from an ``MCPServerConfig``."""
    token = os.getenv(server_cfg.auth_token_env) if getattr(server_cfg, "auth_token_env", None) else None
    if server_cfg.transport == "http":
        return MCPClient(endpoint_url=server_cfg.url, auth_token=token, timeout=server_cfg.timeout,
                         server_name=server_cfg.name)
    return MCPClient(command=server_cfg.command, env=server_cfg.env, timeout=server_cfg.timeout,
                     server_name=server_cfg.name, cwd=getattr(server_cfg, "cwd", None))


__all__ = ["MCPClient", "MCPError", "client_from_config", "MCP_2026_PROTOCOL_VERSION"]
