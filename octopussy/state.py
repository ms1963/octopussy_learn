"""
Persistent runtime state in the data folder.

Settings that are changed at runtime (web UI, CLI) and must survive a restart:

    <data_dir>/state/mcp_servers.json       MCP servers added in the web UI
    <data_dir>/state/tool_permissions.json  tools disabled in the web UI

Files are written atomically. API keys are never stored here: MCP servers keep only
the *name* of the environment variable holding their token (auth_token_env).
"""

import json
import os
import threading
from typing import Any, Dict, List, Optional

_lock = threading.Lock()


def _path(cfg, name: str) -> str:
    return cfg.data_path("state", name)


def read_json(path: str, default: Any) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError):
        return default


def write_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp"
    with _lock:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)


# -- MCP servers added at runtime ------------------------------------------------------
def load_mcp_servers(cfg) -> List[Dict[str, Any]]:
    data = read_json(_path(cfg, "mcp_servers.json"), [])
    return [d for d in data if isinstance(d, dict) and d.get("name")] if isinstance(data, list) else []


def save_mcp_server(cfg, server: Dict[str, Any]) -> None:
    """Add or replace one server (by name)."""
    clean = {k: v for k, v in server.items()
             if k in ("name", "transport", "command", "url", "protocol_version", "env", "timeout", "auth_token_env")
             and v not in (None, "", [])}
    servers = [s for s in load_mcp_servers(cfg) if s.get("name") != clean.get("name")]
    servers.append(clean)
    write_json(_path(cfg, "mcp_servers.json"), servers)


def remove_mcp_server(cfg, name: str) -> bool:
    servers = load_mcp_servers(cfg)
    kept = [s for s in servers if s.get("name") != name]
    if len(kept) == len(servers):
        return False
    write_json(_path(cfg, "mcp_servers.json"), kept)
    return True


def apply_persisted_mcp_servers(cfg) -> int:
    """Append the persisted servers to cfg.mcp.servers (skips names already configured)."""
    from octopussy.config import MCPServerConfig
    known = {s.name for s in cfg.mcp.servers}
    added = 0
    for s in load_mcp_servers(cfg):
        if s["name"] in known:
            continue
        cfg.mcp.servers.append(MCPServerConfig(
            name=s["name"], transport=s.get("transport", "stdio"), command=s.get("command"), url=s.get("url"),
            protocol_version=s.get("protocol_version") or cfg.mcp.protocol_version, env=s.get("env") or {},
            timeout=int(s.get("timeout") or 30), auth_token_env=s.get("auth_token_env")))
        known.add(s["name"])
        added += 1
    return added


# -- tool permissions --------------------------------------------------------------------
def load_disabled_tools(cfg) -> List[str]:
    data = read_json(_path(cfg, "tool_permissions.json"), {})
    return sorted(set(data.get("disabled", []))) if isinstance(data, dict) else []


def save_disabled_tools(cfg, names) -> None:
    write_json(_path(cfg, "tool_permissions.json"), {"disabled": sorted(set(names))})


__all__ = ["read_json", "write_json", "load_mcp_servers", "save_mcp_server", "remove_mcp_server",
           "apply_persisted_mcp_servers", "load_disabled_tools", "save_disabled_tools"]
