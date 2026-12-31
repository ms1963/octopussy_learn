"""
Model Context Protocol, revision 2026-07-28 — the only revision Octopussy speaks.

The 2026-07-28 revision is stateless: there is no ``initialize`` handshake,
no ``ping``, no session id. Every request carries its protocol version and
client capabilities in ``params._meta``; over Streamable HTTP the
``MCP-Protocol-Version``, ``Mcp-Method`` and ``Mcp-Name`` headers mirror the
body and must match it. ``server/discover`` returns the server's versions
and capabilities. Every result carries ``resultType``.
"""

import base64
import re
from typing import Any, Dict, Mapping, Optional

PROTOCOL_VERSION = "2026-07-28"
SUPPORTED_VERSIONS = (PROTOCOL_VERSION,)

# _meta keys
META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_LOG_LEVEL = "io.modelcontextprotocol/logLevel"
META_SERVER_INFO = "io.modelcontextprotocol/serverInfo"

# HTTP headers (compare lower-case)
HEADER_PROTOCOL_VERSION = "mcp-protocol-version"
HEADER_METHOD = "mcp-method"
HEADER_NAME = "mcp-name"

# Methods whose name-like parameter is mirrored in the Mcp-Name header.
NAME_BEARING_METHODS = {"tools/call": "name", "prompts/get": "name", "resources/read": "uri"}

# Methods removed in 2026-07-28; requests for them get an explicit answer.
REMOVED_METHODS = {
    "initialize", "ping", "logging/setLevel", "resources/subscribe", "resources/unsubscribe",
}

# JSON-RPC and MCP error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602          # also "resource not found" since 2026-07-28
INTERNAL_ERROR = -32603
UNAUTHORIZED = -32001            # implementation-defined band (-32000..-32019)
HEADER_MISMATCH = -32020
MISSING_REQUIRED_CLIENT_CAPABILITY = -32021
UNSUPPORTED_PROTOCOL_VERSION = -32022

ERROR_HTTP_STATUS = {
    PARSE_ERROR: 400,
    INVALID_REQUEST: 400,
    INVALID_PARAMS: 400,
    HEADER_MISMATCH: 400,
    MISSING_REQUIRED_CLIENT_CAPABILITY: 400,
    UNSUPPORTED_PROTOCOL_VERSION: 400,
    METHOD_NOT_FOUND: 404,
    UNAUTHORIZED: 401,
}

_HEADER_SAFE = re.compile(r"^[\x20-\x7E]*$")
_B64_SENTINEL = re.compile(r"^=\?base64\?(?P<payload>.*)\?=$")


class MCPError(RuntimeError):
    """A JSON-RPC error returned by an MCP peer."""

    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(f"MCP error {code}: {message}")
        self.code = code
        self.message = message
        self.data = data


def encode_header_value(value: str) -> str:
    """Header-safe form of ``value`` (``=?base64?...?=`` for non-ASCII)."""
    if _HEADER_SAFE.fullmatch(value) and value == value.strip() and not _B64_SENTINEL.fullmatch(value):
        return value
    return "=?base64?" + base64.b64encode(value.encode("utf-8")).decode("ascii") + "?="


def decode_header_value(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    m = _B64_SENTINEL.fullmatch(value)
    if not m:
        return value
    try:
        return base64.b64decode(m.group("payload"), validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None


def request_meta(client_name: str, client_version: str,
                 capabilities: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        META_PROTOCOL_VERSION: PROTOCOL_VERSION,
        META_CLIENT_CAPABILITIES: capabilities or {},
        META_CLIENT_INFO: {"name": client_name, "version": client_version},
    }


def request_headers(method: str, params: Mapping[str, Any]) -> Dict[str, str]:
    """Streamable HTTP routing headers for a request body."""
    headers = {
        "MCP-Protocol-Version": PROTOCOL_VERSION,
        "Mcp-Method": method,
    }
    key = NAME_BEARING_METHODS.get(method)
    if key and isinstance(params.get(key), str):
        headers["Mcp-Name"] = encode_header_value(params[key])
    return headers


def error_response(req_id: Any, code: int, message: str, data: Any = None) -> Dict[str, Any]:
    err: Dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def result_response(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    result.setdefault("resultType", "complete")
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def validate_envelope(body: Mapping[str, Any], headers: Optional[Mapping[str, str]] = None) -> Optional[Dict[str, Any]]:
    """
    The 2026-07-28 validation ladder. Returns an error dict
    (``{"code", "message", "data"?}``) or None when the request is valid.
    ``headers`` must use lower-case keys; None skips the header checks (stdio).
    """
    params = body.get("params")
    meta = params.get("_meta") if isinstance(params, Mapping) else None
    if not isinstance(meta, Mapping):
        return {"code": INVALID_PARAMS,
                "message": f"params._meta must carry '{META_PROTOCOL_VERSION}' and '{META_CLIENT_CAPABILITIES}'"}
    missing = [k for k in (META_PROTOCOL_VERSION, META_CLIENT_CAPABILITIES) if k not in meta]
    if missing:
        return {"code": INVALID_PARAMS, "message": f"params._meta is missing: {', '.join(missing)}"}
    version = meta[META_PROTOCOL_VERSION]
    if headers is not None:
        if headers.get(HEADER_PROTOCOL_VERSION) is None or headers.get(HEADER_PROTOCOL_VERSION) != version:
            return {"code": HEADER_MISMATCH,
                    "message": "MCP-Protocol-Version header does not match params._meta"}
        method = body.get("method")
        if headers.get(HEADER_METHOD) != method:
            return {"code": HEADER_MISMATCH, "message": "Mcp-Method header does not match the method"}
        key = NAME_BEARING_METHODS.get(method)
        if key and params.get(key) is not None and decode_header_value(headers.get(HEADER_NAME)) != params.get(key):
            return {"code": HEADER_MISMATCH, "message": f"Mcp-Name header does not match params.{key}"}
    if not isinstance(version, str):
        return {"code": INVALID_PARAMS, "message": "protocol version must be a string"}
    if version not in SUPPORTED_VERSIONS:
        return {"code": UNSUPPORTED_PROTOCOL_VERSION, "message": f"Unsupported protocol version '{version}'",
                "data": {"supported": list(SUPPORTED_VERSIONS), "requested": version}}
    return None


__all__ = [name for name in dir() if name.isupper()] + [
    "MCPError", "encode_header_value", "decode_header_value", "request_meta", "request_headers",
    "error_response", "result_response", "validate_envelope",
]
