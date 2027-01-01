"""
Run Octopussy as an MCP 2026-07-28 server.

    python -m octopussy.mcp                      # stdio (for MCP hosts)
    python -m octopussy.mcp --http --port 8765   # Streamable HTTP on 127.0.0.1

HTTP needs a bearer key: OCTOPUSSY_ADMIN_KEY (admin) or keys registered in
the AuthManager. stdio trusts its parent process; dangerous tools stay hidden.
"""

import argparse
import logging
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m octopussy.mcp", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--http", action="store_true", help="Streamable HTTP instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--path", default="/mcp")
    ap.add_argument("--workspace", default=None,
                    help="folder with wiki/ (resources); default: data_dir of the configuration")
    ap.add_argument("--tools-dir", action="append", default=[], help="extra polyglot tool folder")
    args = ap.parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

    from octopussy.mcp.server import MCPServerHandler, serve_http, serve_stdio
    from octopussy.security.auth import AuthManager
    from octopussy.tools.builtin import create_default_registry
    import os
    from octopussy.tools.polyglot import register_polyglot_tools

    from octopussy.config import get_config
    cfg = get_config()
    wiki_dir = None
    if args.workspace is None:
        args.workspace = cfg.data_path()
        wiki_dir = cfg.wiki_path()
    registry = create_default_registry()
    if args.tools_dir:
        for err in register_polyglot_tools(registry, args.tools_dir):
            print(f"[octopussy-mcp] tool not loaded: {err}", file=sys.stderr)
    if args.http:
        auth = AuthManager(store_path=cfg.data_path("auth", "users.json"))
        if auth.generated_admin_key_file:
            print(f"[octopussy-mcp] generated admin key written to {auth.generated_admin_key_file} "
                  "(set OCTOPUSSY_ADMIN_KEY to choose one)", file=sys.stderr)
        handler = MCPServerHandler(registry, auth, workspace_dir=args.workspace, wiki_dir=wiki_dir)
        serve_http(handler, args.host, args.port, args.path)
    else:
        handler = MCPServerHandler(registry, None, workspace_dir=args.workspace, require_auth=False,
                                   wiki_dir=wiki_dir)
        serve_stdio(handler)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
