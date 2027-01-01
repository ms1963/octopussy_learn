"""Check a polyglot tool folder: python3 scripts/validate_tool.py <folder>."""
import json
import sys
from pathlib import Path

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
if folder is None or not (folder / "tool.json").is_file():
    print("usage: validate_tool.py <folder with tool.json>")
    sys.exit(2)
try:
    from octopussy.tools.polyglot import ToolManifest
except ImportError:
    print("octopussy is not importable; run from the repository root")
    sys.exit(2)
try:
    m = ToolManifest.from_dict(json.loads((folder / "tool.json").read_text(encoding="utf-8")))
except ValueError as e:
    print(f"INVALID: {e}")
    sys.exit(1)
print(f"OK: {m.name} ({m.risk}), command {m.command}")
