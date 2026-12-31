"""
Polyglot tools: tools written in any programming language.

Compatible with the tool folder format of Mercury-Agent-featuring-Jev. A tool
is a folder with a ``tool.json`` manifest and an executable::

    my_tool/
      tool.json   {"name": "word_count", "description": "...", "risk": "safe",
                   "parameters": {"type": "object", "properties": {...}, "required": [...]},
                   "command": ["python3", "main.py"],
                   "build": ["gcc", "-O2", "-o", "main", "main.c"],   # optional
                   "timeoutMs": 15000, "requires": ["python3"],
                   "untrustedOutput": false, "maxOutputChars": 20000}
      main.py

Protocol: Octopussy writes the arguments as one JSON object to stdin. The
tool writes its result to stdout, either as JSON
``{"content": "...", "isError": false, "data": {...}}`` or as plain text.
A non-zero exit code is an error.

Security:
- argv execution, never a shell; the child runs in the tool folder with a
  scrubbed environment (no API keys) plus ``OCTOPUSSY_WORKDIR``;
- timeout per call, output limit;
- the folder is fingerprinted (SHA-256) at load time; a call is refused when
  any file changed afterwards (the model could otherwise rewrite the tool
  through file_write and run new code);
- risk level from the manifest feeds the harness policy (approval for
  dangerous tools).
"""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from octopussy.tools.base import RISK_LEVELS, ToolDefinition
from octopussy.tools.schema import normalize_input_schema

MANIFEST = "tool.json"
NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
MAX_FINGERPRINT_FILES = 2000
MAX_FINGERPRINT_BYTES = 64 * 1024 * 1024
BUILD_TIMEOUT_SEC = 180
_ENV_PASSTHROUGH = ("PATH", "LANG", "LC_ALL", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")


class PolyglotToolError(RuntimeError):
    """The polyglot tool reported an error (isError, exit code, timeout)."""


@dataclass
class ToolManifest:
    name: str
    description: str
    command: List[str]
    parameters: Dict[str, Any] = field(default_factory=lambda: {"type": "object", "properties": {}})
    risk: str = "moderate"
    build: Optional[List[str]] = None
    timeout_ms: int = 30_000
    requires: List[str] = field(default_factory=list)
    untrusted_output: bool = False
    max_output_chars: Optional[int] = None
    title: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ToolManifest":
        errors = []
        name = data.get("name")
        if not isinstance(name, str) or not NAME_RE.match(name):
            errors.append("name must match ^[a-zA-Z0-9_-]{1,64}$")
        desc = data.get("description")
        if not isinstance(desc, str) or not desc.strip():
            errors.append("description is required")
        cmd = data.get("command")
        if not (isinstance(cmd, list) and cmd and all(isinstance(c, str) for c in cmd)):
            errors.append("command must be a non-empty list of strings")
        risk = data.get("risk", "moderate")
        if risk not in RISK_LEVELS:
            errors.append(f"risk must be one of {RISK_LEVELS}")
        build = data.get("build")
        if build is not None and not (isinstance(build, list) and build and all(isinstance(c, str) for c in build)):
            errors.append("build must be a list of strings")
        timeout = data.get("timeoutMs", 30_000)
        if not isinstance(timeout, (int, float)) or not 100 <= timeout <= 600_000:
            errors.append("timeoutMs must be between 100 and 600000")
        params = data.get("parameters", {"type": "object", "properties": {}})
        if not isinstance(params, dict):
            errors.append("parameters must be a JSON Schema object")
        if errors:
            raise ValueError("; ".join(errors))
        return cls(
            name=name, description=desc.strip(), command=list(cmd), parameters=params, risk=risk,
            build=list(build) if build else None, timeout_ms=int(timeout),
            requires=list(data.get("requires", [])), untrusted_output=bool(data.get("untrustedOutput", False)),
            max_output_chars=data.get("maxOutputChars"), title=data.get("title"),
        )


def fingerprint_dir(directory: str) -> str:
    """SHA-256 over relative path, mode bit and content of every file (sorted)."""
    root = Path(directory)
    h = hashlib.sha256()
    files = 0
    size = 0

    def walk(d: Path):
        nonlocal files, size
        for entry in sorted(d.iterdir(), key=lambda p: p.name):
            rel = entry.relative_to(root).as_posix()
            if entry.name == "__pycache__":
                continue
            if entry.is_symlink():
                h.update(f"L\0{rel}\0{os.readlink(entry)}\0".encode())
            elif entry.is_dir():
                h.update(f"D\0{rel}\0".encode())
                walk(entry)
            elif entry.is_file():
                st = entry.stat()
                files += 1
                size += st.st_size
                if files > MAX_FINGERPRINT_FILES or size > MAX_FINGERPRINT_BYTES:
                    raise ValueError(f"tool folder too large to pin: {directory}")
                x = "x" if st.st_mode & 0o111 else "-"
                h.update(f"F\0{rel}\0{x}\0".encode())
                h.update(entry.read_bytes())

    walk(root)
    return h.hexdigest()


def parse_tool_output(stdout: str) -> Tuple[str, bool, Any]:
    """Return (content, is_error, data) from a tool's stdout."""
    text = (stdout or "").strip()
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and "content" in obj:
                content = obj["content"]
                if not isinstance(content, str):
                    content = json.dumps(content, ensure_ascii=False)
                return content, bool(obj.get("isError", False)), obj.get("data")
        except ValueError:
            pass
    return text, False, None


def _scrubbed_env(workdir: str) -> Dict[str, str]:
    env = {k: os.environ[k] for k in _ENV_PASSTHROUGH if k in os.environ}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env["OCTOPUSSY_WORKDIR"] = workdir
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["HOME"] = workdir
    return env


class PolyglotTool:
    """Callable that runs one polyglot tool folder."""

    def __init__(self, directory: str, manifest: ToolManifest, workdir: Optional[str] = None):
        self.directory = str(Path(directory).resolve())
        self.manifest = manifest
        self.workdir = str(Path(workdir or os.getcwd()).resolve())
        self._lock = threading.Lock()
        self._built = False
        self.pinned = fingerprint_dir(self.directory)

    def _ensure_built(self):
        if self._built or not self.manifest.build:
            self._built = True
            return
        target = self.manifest.command[0]
        if target.startswith("./") and not (Path(self.directory) / target).exists():
            proc = subprocess.run(self.manifest.build, cwd=self.directory, capture_output=True, text=True,
                                  timeout=BUILD_TIMEOUT_SEC, env=_scrubbed_env(self.directory))
            if proc.returncode != 0:
                raise PolyglotToolError(f"build failed for {self.manifest.name}: {proc.stderr or proc.stdout}")
            # Re-pin after our own build step (the binary is a new file).
            self.pinned = fingerprint_dir(self.directory)
        self._built = True

    def __call__(self, **arguments) -> str:
        m = self.manifest
        with self._lock:
            if fingerprint_dir(self.directory) != self.pinned:
                raise PolyglotToolError(
                    f"Refused: the files of tool {m.name} changed since it was loaded. "
                    "Review the change and reload the tool."
                )
            self._ensure_built()
        try:
            proc = subprocess.run(
                m.command, cwd=self.directory, input=json.dumps(arguments, ensure_ascii=False),
                capture_output=True, text=True, timeout=m.timeout_ms / 1000.0,
                env=_scrubbed_env(self.workdir),
            )
        except subprocess.TimeoutExpired:
            raise PolyglotToolError(f"Tool timed out after {m.timeout_ms} ms") from None
        except FileNotFoundError as e:
            raise PolyglotToolError(f"cannot start {m.command[0]}: {e}") from None
        limit = m.max_output_chars or 20_000
        if proc.returncode != 0:
            raise PolyglotToolError(f"exit {proc.returncode}\n{(proc.stderr or proc.stdout)[:limit]}")
        content, is_error, _data = parse_tool_output(proc.stdout)
        if is_error:
            raise PolyglotToolError(content[:limit])
        return content[:limit]


def load_tool_dir(directory: str, workdir: Optional[str] = None) -> ToolDefinition:
    path = Path(directory)
    data = json.loads((path / MANIFEST).read_text(encoding="utf-8"))
    m = ToolManifest.from_dict(data)
    missing = [r for r in m.requires if shutil.which(r) is None]
    if missing:
        raise ValueError(f"{m.name}: required programs not found: {', '.join(missing)}")
    runner = PolyglotTool(str(path), m, workdir)
    return ToolDefinition(
        name=m.name, description=m.description, parameters=normalize_input_schema(m.parameters),
        func=runner, title=m.title, risk=m.risk, untrusted_output=m.untrusted_output,
        source=f"polyglot:{runner.directory}",
    )


def load_polyglot_tools(dirs: Iterable[str], workdir: Optional[str] = None) -> Tuple[List[ToolDefinition], List[str]]:
    """
    Load every tool folder below the given directories (a directory may
    itself be a tool folder). Returns (tools, errors); a broken tool never
    stops the others from loading.
    """
    tools: List[ToolDefinition] = []
    errors: List[str] = []
    for base in dirs:
        base_path = Path(base)
        if not base_path.is_dir():
            continue
        candidates = [base_path] if (base_path / MANIFEST).is_file() else sorted(
            p for p in base_path.iterdir() if p.is_dir() and (p / MANIFEST).is_file()
        )
        for cand in candidates:
            try:
                tools.append(load_tool_dir(str(cand), workdir))
            except Exception as e:
                errors.append(f"{cand}: {e}")
    return tools, errors


def register_polyglot_tools(registry, dirs: Iterable[str], workdir: Optional[str] = None,
                            override: bool = False) -> List[str]:
    """Register polyglot tools; returns the errors. Built-in names are not overridden unless asked."""
    tools, errors = load_polyglot_tools(dirs, workdir)
    for t in tools:
        if registry.get(t.name) is not None and not override:
            errors.append(f"{t.name}: name already registered, skipped")
            continue
        registry.register(t)
    return errors


# ---------------------------------------------------------------------------
# Scaffolding
# ---------------------------------------------------------------------------

_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "python": {
        "command": ["python3", "main.py"], "requires": ["python3"],
        "files": {"main.py": '''import json
import sys

args = json.load(sys.stdin)
text = str(args.get("text", ""))
print(json.dumps({"content": text.upper(), "isError": False, "data": {"length": len(text)}}))
'''},
    },
    "node": {
        "command": ["node", "main.js"], "requires": ["node"],
        "files": {"main.js": '''let input = "";
process.stdin.on("data", (c) => (input += c));
process.stdin.on("end", () => {
  const args = JSON.parse(input || "{}");
  const text = String(args.text ?? "");
  console.log(JSON.stringify({ content: text.toUpperCase(), isError: false, data: { length: text.length } }));
});
'''},
    },
    "bash": {
        "command": ["bash", "main.sh"], "requires": ["bash", "python3"],
        "files": {"main.sh": '''#!/usr/bin/env bash
# Reads the JSON arguments from stdin; plain-text output is allowed.
set -euo pipefail
args="$(cat)"
text="$(printf '%s' "$args" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("text",""))')"
printf '%s\\n' "${text^^}"
'''},
    },
    "c": {
        "command": ["./main"], "build": ["cc", "-O2", "-o", "main", "main.c"], "requires": ["cc"],
        "files": {"main.c": r'''/* Minimal C tool: uppercases the whole stdin JSON value of "text". */
#include <ctype.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    static char buf[65536];
    size_t n = fread(buf, 1, sizeof(buf) - 1, stdin);
    buf[n] = '\0';
    char *p = strstr(buf, "\"text\"");
    if (!p) { printf("{\"content\": \"missing text\", \"isError\": true}\n"); return 0; }
    p = strchr(p + 6, '"');
    if (!p) { printf("{\"content\": \"bad input\", \"isError\": true}\n"); return 0; }
    p++;
    for (; *p && *p != '"'; p++) {
        if (*p == '\\' && p[1]) { putchar(p[1]); p++; continue; }
        putchar(toupper((unsigned char)*p));
    }
    putchar('\n');
    return 0;
}
'''},
    },
}

LANGUAGES = tuple(_TEMPLATES)


def scaffold_tool(parent: str, name: str, language: str = "python", description: Optional[str] = None) -> Path:
    """Create a new polyglot tool folder ``parent/name`` from a template."""
    if not NAME_RE.match(name):
        raise ValueError("name must match ^[a-zA-Z0-9_-]{1,64}$")
    if language not in _TEMPLATES:
        raise ValueError(f"language must be one of {LANGUAGES}")
    tpl = _TEMPLATES[language]
    target = Path(parent) / name
    if target.exists():
        raise FileExistsError(f"{target} already exists")
    target.mkdir(parents=True)
    manifest = {
        "name": name,
        "description": description or f"Uppercases the given text ({language} example tool).",
        "risk": "safe",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "Text to transform"}},
            "required": ["text"],
            "additionalProperties": False,
        },
        "command": tpl["command"],
        "timeoutMs": 15000,
        "requires": tpl["requires"],
    }
    if "build" in tpl:
        manifest["build"] = tpl["build"]
    (target / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    for fname, content in tpl["files"].items():
        f = target / fname
        f.write_text(content, encoding="utf-8")
        if fname.endswith(".sh"):
            f.chmod(f.stat().st_mode | stat.S_IXUSR)
    return target


__all__ = [
    "ToolManifest", "PolyglotTool", "PolyglotToolError", "fingerprint_dir", "parse_tool_output",
    "load_tool_dir", "load_polyglot_tools", "register_polyglot_tools", "scaffold_tool", "LANGUAGES",
]
