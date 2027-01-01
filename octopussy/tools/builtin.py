"""
Built-in Tools Catalog for Octopussy Agentic AI Platform.

Design Patterns Applied:
- GoF Command & Registry Pattern: Uniform executable abstraction (@tool).
- POSA Reflection & Interceptor: Execution telemetry, rate bounds, safety inspection.
- POSA Whole-Part: Comprehensive tool suites aggregated under ToolRegistry.
- Andrei Karpathy's LLM Wiki integration: Persistent auto-synthesizing knowledge graph.

All tools do real work; failures are raised as errors, never replaced by invented results.
"""

import os
import re
import csv
import json
import io
import math
import subprocess
import time
import urllib.request
import urllib.parse
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional

from octopussy.tools.base import tool
from octopussy.tools.registry import ToolRegistry
from octopussy.memory.wiki import KarpathyLLMWiki
from octopussy.llm.tool import llm_generate
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine


# ---------------------------------------------------------------------------
# HTML Text Extractor (Zero-dependency parser for web_fetch)
# ---------------------------------------------------------------------------
class _HTMLTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.reset()
        self.strict = False
        self.convert_charrefs = True
        self.text_parts: List[str] = []
        self._ignore = False

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style", "noscript", "svg"):
            self._ignore = True

    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style", "noscript", "svg"):
            self._ignore = False

    def handle_data(self, data):
        if not self._ignore:
            stripped = data.strip()
            if stripped:
                self.text_parts.append(stripped)

    def get_text(self) -> str:
        return " ".join(self.text_parts)


# ---------------------------------------------------------------------------
# Tool Implementations
# ---------------------------------------------------------------------------

@tool(
    name="shell",
    description="Execute safe system commands in a controlled subshell environment. Returns stdout, stderr and exit code.",
    risk="dangerous",
    params={"command": "Shell command line to run", "timeout_sec": "Timeout in seconds"},
)
def shell(command: str, timeout_sec: int = 15) -> str:
    """Execute shell command with strict timeout and return formatted output."""
    # Disallow destructive system root wipes
    destructive_patterns = [r"rm\s+-rf\s+/\s*$", r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;", r"mkfs"]
    for pat in destructive_patterns:
        if re.search(pat, command):
            return "Execution rejected: Destructive system command prohibited."
    try:
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_sec
        )
        return (
            f"Exit Code: {proc.returncode}\n"
            f"STDOUT:\n{proc.stdout.strip()}\n"
            f"STDERR:\n{proc.stderr.strip()}"
        )
    except subprocess.TimeoutExpired:
        return f"Error: Command timed out after {timeout_sec}s."
    except Exception as e:
        return f"Shell execution failure: {str(e)}"


@tool(
    name="file_read",
    description="Read content from a UTF-8 encoded text file with optional line offset and line limit.",
    params={"path": "Path of the file", "offset": "Number of lines to skip", "limit": "Maximum number of lines"},
    untrusted_output=True,
)
def file_read(path: str, offset: int = 0, limit: Optional[int] = None) -> str:
    """Read a local file with slice bounds."""
    if not os.path.exists(path):
        return f"Error: File not found at '{path}'"
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        if offset > 0:
            lines = lines[offset:]
        if limit is not None and limit > 0:
            lines = lines[:limit]
        return "".join(lines)
    except Exception as e:
        return f"File read error: {str(e)}"


@tool(
    name="file_write",
    description="Write or append content into a file at path. Creates parent directories if missing.",
    risk="dangerous",
    params={"path": "Target file path", "content": "Text to write", "mode": "'w' overwrites, 'a' appends"},
)
def file_write(path: str, content: str, mode: str = "w") -> str:
    """Write text content to file ('w' for overwrite, 'a' for append)."""
    if mode not in ("w", "a"):
        return "Error: mode must be 'w' (write) or 'a' (append)."
    try:
        dirname = os.path.dirname(path)
        if dirname:
            os.makedirs(dirname, exist_ok=True)
        with open(path, mode, encoding="utf-8") as f:
            f.write(content)
        return f"Successfully wrote {len(content)} characters to '{path}'."
    except Exception as e:
        return f"File write error: {str(e)}"


@tool(
    name="file_list",
    description="List files and directories within a target directory path.",
    risk="safe",
    params={"path": "Directory to list"},
)
def file_list(path: str = ".") -> str:
    """List directory contents with file metadata (size, type)."""
    if not os.path.exists(path):
        return f"Error: Directory '{path}' does not exist."
    try:
        entries = []
        for item in sorted(os.listdir(path)):
            full = os.path.join(path, item)
            kind = "DIR" if os.path.isdir(full) else "FILE"
            size = os.path.getsize(full) if os.path.isfile(full) else 0
            entries.append(f"[{kind}] {item} ({size} bytes)")
        return "\n".join(entries) if entries else "(Empty directory)"
    except Exception as e:
        return f"File listing error: {str(e)}"


@tool(
    name="calculator",
    description="Evaluate safe mathematical expressions. Supports math module constants and functions (sin, cos, sqrt, pi, etc.).",
    risk="safe",
)
def calculator(expression: str) -> str:
    """Perform safe mathematical calculation.

    Args:
        expression: Arithmetic expression, e.g. "sqrt(16) + 2**3"
    """
    import ast
    import operator as op
    funcs = {k: v for k, v in math.__dict__.items() if not k.startswith("_")}
    funcs.update({"abs": abs, "round": round, "min": min, "max": max})
    bin_ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
               ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: op.pow}
    unary_ops = {ast.UAdd: op.pos, ast.USub: op.neg}

    def ev(node):
        # Only literals, names of math functions/constants, arithmetic and calls are allowed.
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in bin_ops:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("exponent too large")
            return bin_ops[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in unary_ops:
            return unary_ops[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Name) and node.id in funcs and not callable(funcs[node.id]):
            return funcs[node.id]
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in funcs
                and callable(funcs[node.func.id]) and not node.keywords):
            return funcs[node.func.id](*[ev(a) for a in node.args])
        raise ValueError(f"unsupported element '{type(node).__name__}'")

    try:
        if len(expression) > 500:
            return "Error: expression too long."
        return str(ev(ast.parse(expression.strip(), mode="eval")))
    except Exception as e:
        return f"Error: {str(e)}"


@tool(
    name="python_repl",
    description="Execute Python 3 code in the agent process and return stdout. Not isolated: prefer code_sandbox.",
    risk="dangerous",
    params={"code": "Python source code"},
)
def python_repl(code: str) -> str:
    """Execute Python code snippet safely capturing stdout and returning printed output."""
    import sys
    # Basic guardrail against destructive introspection
    if "os.system" in code or "subprocess" in code or "__subclasses__" in code:
        return "Execution rejected by safety guardrail."
    old_stdout = sys.stdout
    redirected = io.StringIO()
    try:
        sys.stdout = redirected
        scope: Dict[str, Any] = {}
        exec(code, scope)
        output = redirected.getvalue()
        return output.strip() if output.strip() else "Executed successfully (no stdout output)"
    except Exception as e:
        return f"Execution Error (Python REPL): {str(e)}"
    finally:
        sys.stdout = old_stdout


def _check_allowed_host(url: str) -> None:
    """Enforce security.allowed_domains for the network tools (empty list = every host)."""
    from octopussy.config import get_config
    from octopussy.security.harness import host_allowed
    allowed = get_config().security.allowed_domains
    if not allowed:
        return
    host = urllib.parse.urlparse(url).hostname or ""
    if not host_allowed(host, allowed):
        raise PermissionError(f"Host '{host}' is not in security.allowed_domains")


@tool(
    name="http_request",
    description="Perform HTTP GET/POST/PUT/DELETE requests with custom headers and JSON body.",
    risk="dangerous",
    params={"url": "Target URL (http or https)", "method": "GET, POST, PUT or DELETE",
            "headers": "Request headers", "data": "Request body", "timeout_sec": "Timeout in seconds"},
    untrusted_output=True,
)
def http_request(
    url: str,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    data: Optional[str] = None,
    timeout_sec: int = 10
) -> str:
    """Send an HTTP request via urllib.request and return the response."""
    _check_allowed_host(url)
    try:
        method = method.upper()
        payload = data.encode("utf-8") if data else None
        req = urllib.request.Request(url, data=payload, headers=headers or {}, method=method)
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return f"Status: {resp.status}\nBody:\n{body[:4000]}"
    except urllib.error.HTTPError as e:
        return f"HTTP Error {e.code}: {e.reason}"
    except Exception as e:
        return f"HTTP Request Error: {str(e)}"


@tool(
    name="json_processor",
    description="Parse, format, filter, and extract keys from JSON strings or JSON arrays.",
    risk="safe",
    params={"json_string": "JSON text", "query_key": "Dotted path, e.g. a.b.0",
            "query_path": "Alias of query_key"},
)
def json_processor(json_string: str, query_key: Optional[str] = None, query_path: Optional[str] = None) -> str:
    """Process JSON string with optional key query or formatting."""
    query_key = query_path or query_key
    try:
        parsed = json.loads(json_string)
        if query_key:
            keys = query_key.split(".")
            curr = parsed
            for k in keys:
                if isinstance(curr, dict) and k in curr:
                    curr = curr[k]
                elif isinstance(curr, list) and k.isdigit() and int(k) < len(curr):
                    curr = curr[int(k)]
                else:
                    return f"Error: Key '{query_key}' not found in JSON."
            return str(curr) if isinstance(curr, str) else json.dumps(curr, indent=2)
        return json.dumps(parsed, indent=2)
    except Exception as e:
        return f"JSON Processing Error: {str(e)}"


@tool(
    name="regex_search",
    description="Perform regex search on input text and extract matched groups.",
    risk="safe",
    params={"pattern": "Python regular expression", "text": "Text to search"},
)
def regex_search(pattern: str, text: str) -> str:
    """Run regular expression search and return matches."""
    try:
        matches = re.findall(pattern, text)
        if not matches:
            return "No matches found."
        return json.dumps(matches, indent=2)
    except Exception as e:
        return f"Regex Error: {str(e)}"


@tool(
    name="system_self_diagnose",
    description="Run the Octopussy Doctor autonomous self-diagnosis and auto-repair engine.",
    params={"auto_repair": "Apply automatic repairs (writes files)"},
)
def system_self_diagnose(auto_repair: bool = True) -> str:
    """Run full diagnostic checks and return structured diagnostic health report."""
    report = SelfDiagnosisEngine.diagnose_and_repair(auto_repair=auto_repair)
    return json.dumps(report, indent=2)


def _configured_wiki(wiki_dir: Optional[str]) -> KarpathyLLMWiki:
    """The wiki of the configuration (memory.wiki_dir / OCTOPUSSY_WIKI_DIR / <data_dir>/wiki)."""
    from octopussy.config import get_config
    cfg = get_config()
    return KarpathyLLMWiki(cfg.resolve(wiki_dir) if wiki_dir else cfg.wiki_path(),
                           auto_synthesis=cfg.memory.auto_synthesis)


@tool(
    name="wiki_search",
    description="Search Andrey Karpathy's LLM Wiki knowledge graph for articles and concept synthesis.",
    risk="safe",
    params={"query": "Search words", "wiki_dir": "Wiki directory (default: the configured wiki)"},
)
def wiki_search(query: str, wiki_dir: Optional[str] = None) -> str:
    """Search the LLM Wiki graph."""
    wiki = _configured_wiki(wiki_dir)
    res = wiki.search(query)
    if not res:
        return f"No wiki pages found matching query: '{query}'."
    out = []
    for r in res:
        out.append(f"=== {r['title']} ===\nFile: {r.get('path', 'unknown')}\nExcerpt:\n{r['snippet']}")
    return "\n\n".join(out)


@tool(
    name="wiki_write",
    description="Synthesize or update a knowledge page in Andrey Karpathy's LLM Wiki and update index.",
    params={"title": "Page title", "content": "Markdown content",
            "wiki_dir": "Wiki directory (default: the configured wiki)"},
)
def wiki_write(title: str, content: str, wiki_dir: Optional[str] = None) -> str:
    """Create or append to an LLM Wiki knowledge page."""
    wiki = _configured_wiki(wiki_dir)
    path = wiki.add_page(title, content)
    return f"Wiki page successfully written to '{path}'. LLM Wiki Index updated."


def _searxng_search(base_url: str, query: str, max_results: int) -> list:
    url = f"{base_url.rstrip('/')}/search?" + urllib.parse.urlencode({"q": query, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": "Octopussy-Agent", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as response:
        data = json.loads(response.read().decode("utf-8", errors="replace"))
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
            for r in data.get("results", [])[:max_results]]


def _duckduckgo_search(query: str, max_results: int) -> list:
    url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:109.0) Gecko/20100101 Firefox/119.0"})
    with urllib.request.urlopen(req, timeout=10) as response:
        html = response.read().decode("utf-8", errors="replace")
    import html as html_lib
    links = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, re.S)
    results = []
    for i, (href, title) in enumerate(links[:max_results]):
        if "uddg=" in href:  # DuckDuckGo redirect link: the real target is in uddg
            href = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg", [href])[0])
        clean = lambda t: html_lib.unescape(re.sub(r"<[^>]+>", "", t)).strip()
        results.append({"title": clean(title), "url": href, "snippet": clean(snippets[i]) if i < len(snippets) else ""})
    return results


@tool(
    name="web_search",
    description=("Search the web and return result titles, URLs and snippets. Uses the self-hosted "
                 "SearXNG instance in OCTO_SEARXNG_URL when set, otherwise DuckDuckGo's HTML endpoint."),
    params={"query": "Search query", "max_results": "Maximum number of results"},
    untrusted_output=True,
)
def web_search(query: str, max_results: int = 5) -> str:
    """Real web search. Network or parsing failures raise an error; nothing is made up."""
    max_results = max(1, min(int(max_results), 20))
    searx = os.getenv("OCTO_SEARXNG_URL")
    engine = "SearXNG" if searx else "DuckDuckGo"
    _check_allowed_host(searx or "https://html.duckduckgo.com/")
    try:
        results = _searxng_search(searx, query, max_results) if searx else _duckduckgo_search(query, max_results)
    except Exception as e:
        raise RuntimeError(f"web_search via {engine} failed: {e}") from e
    if not results:
        return f"Web search via {engine} for '{query}': no results."
    lines = [f"Web search via {engine} for '{query}':"]
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r['title']}\n   {r['url']}\n   {r['snippet']}")
    return "\n".join(lines)


@tool(
    name="web_fetch",
    description="Fetch a remote web page, extract cleaned readable text, and strip HTML/script tags.",
    params={"url": "Page URL", "timeout_sec": "Timeout in seconds"},
    untrusted_output=True,
)
def web_fetch(url: str, timeout_sec: int = 10) -> str:
    """Fetch URL and extract clean, readable plain text from HTML."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    _check_allowed_host(url)
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Octopussy-Agent/2026.1 (Robots-Compliant Web Reader)"}
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as response:
            raw_html = response.read().decode("utf-8", errors="replace")
            extractor = _HTMLTextExtractor()
            extractor.feed(raw_html)
            clean_text = extractor.get_text()
            trimmed = clean_text[:3500]
            return f"URL: {url}\nExtracted Content ({len(clean_text)} chars):\n\n{trimmed}"
    except Exception as e:
        return f"Error fetching URL '{url}': {str(e)}"


@tool(
    name="create_agent",
    description="Dynamically instantiate and register a specialized sub-agent with defined persona, system prompt, and tools.",
    params={"name": "Agent name", "role": "Role of the agent", "description": "What the agent does",
            "skills": "Tool names the agent may use"},
)
def create_agent(name: str, role: str, description: str, skills: Optional[List[str]] = None) -> str:
    """
    Factory tool to create and declare a new agent archetype dynamically.
    Stores agent archetype descriptor into the system registry.
    """
    skills_list = skills or ["shell", "calculator", "file_read"]
    agent_manifest = {
        "name": name,
        "role": role,
        "description": description,
        "skills": skills_list,
        "status": "READY",
        "created_at": time.strftime("%Y-%m-%d"),
    }
    from octopussy.config import get_config
    target_dir = get_config().agents_path()
    os.makedirs(target_dir, exist_ok=True)
    file_path = os.path.join(target_dir, f"{name.lower().replace(' ', '_')}.json")
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(agent_manifest, f, indent=2)
    return (
        f"Specialized Agent '{name}' successfully created!\n"
        f"Role: {role}\n"
        f"Assigned Tools: {', '.join(skills_list)}\n"
        f"Manifest persisted: {file_path}"
    )


@tool(
    name="csv_query",
    description="Parse and query CSV data files, filtering rows matching a specific column value or returning summary stats.",
    params={"file_path": "Path of the CSV file", "filter_col": "Column to filter on", "filter_val": "Value the column must equal (case-insensitive)", "limit": "Maximum number of rows"},
    untrusted_output=True,
)
def csv_query(file_path: str, filter_col: Optional[str] = None, filter_val: Optional[str] = None, limit: int = 10) -> str:
    """Query a CSV file with filtering and header inspection."""
    if not os.path.exists(file_path):
        return f"Error: CSV file not found at '{file_path}'"
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            matches = []
            for row in reader:
                if filter_col and filter_val:
                    if row.get(filter_col, "").strip().lower() == filter_val.strip().lower():
                        matches.append(row)
                else:
                    matches.append(row)
                if len(matches) >= limit:
                    break
            
            output = {
                "columns": fieldnames,
                "matches_count": len(matches),
                "sample_rows": matches
            }
            return json.dumps(output, indent=2)
    except Exception as e:
        return f"CSV query error: {str(e)}"


@tool(
    name="git_status",
    description="Inspect git repository status, current branch, and changed files.",
    risk="safe",
    params={"repo_dir": "Repository directory"},
)
def git_status(repo_dir: str = ".") -> str:
    """Execute git status in the specified directory."""
    try:
        res = subprocess.run(
            ["git", "status", "--short", "--branch"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=5
        )
        if res.returncode != 0:
            return f"Git not initialized or error: {res.stderr.strip()}"
        return res.stdout.strip() if res.stdout.strip() else "(Clean working directory)"
    except Exception as e:
        return f"Git status error: {str(e)}"


@tool(
    name="env_var",
    description="Read or inspect non-sensitive environment variables safely. Values of secret-like names are masked.",
    params={"var_name": "Name of the environment variable"},
)
def env_var(var_name: str) -> str:
    """Get the value of an environment variable, masking sensitive secrets."""
    val = os.getenv(var_name)
    if val is None:
        return f"Environment variable '{var_name}' is not set."
    # Secret redaction check
    sensitive_keys = ["KEY", "SECRET", "PASSWORD", "TOKEN", "AUTH", "PASS"]
    if any(s in var_name.upper() for s in sensitive_keys):
        masked = val[:3] + "..." + val[-3:] if len(val) > 6 else "***"
        return f"{var_name}={masked} (REDACTED FOR SECURITY)"
    return f"{var_name}={val}"


# ---------------------------------------------------------------------------
# Default Tool Registry Factory (GoF Factory Pattern)
# ---------------------------------------------------------------------------

@tool(
    name="code_sandbox",
    description="Execute Python, JavaScript/Node, or Bash code in a bounded subprocess (timeout, scrubbed environment). Not a container: treat as dangerous.",
    risk="dangerous",
    params={"code": "Source code to run", "language": "python, bash or node", "timeout_sec": "Timeout in seconds (1-30)"},
)
def code_sandbox(code: str, language: str = "python", timeout_sec: int = 10) -> str:
    """
    Execute code in a bounded subprocess sandbox.
    Enforces process timeouts, environment isolation, and output bounds.
    Supported languages: python (default), bash/sh, node/javascript.
    """
    lang = language.lower().strip()
    timeout = max(1, min(int(timeout_sec), 30))
    
    # Static safety check against fork bombs and destructive wipes
    disallowed_patterns = [r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;", r"rm\s+-rf\s+/\s*$", r"mkfs", r"dd\s+if=/dev/zero"]
    for pat in disallowed_patterns:
        if re.search(pat, code, re.IGNORECASE):
            return "Execution rejected: Destructive system pattern detected."

    import tempfile
    ext_map = {"python": ".py", "py": ".py", "bash": ".sh", "sh": ".sh", "node": ".js", "javascript": ".js", "js": ".js"}
    ext = ext_map.get(lang, ".py")
    
    # Restrict environment to prevent leaking secrets/keys
    safe_env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "LANG": "en_US.UTF-8",
        "LC_ALL": "en_US.UTF-8",
        "PYTHONUNBUFFERED": "1"
    }

    try:
        with tempfile.NamedTemporaryFile("w", suffix=ext, delete=False, encoding="utf-8") as tf:
            tf.write(code)
            temp_path = tf.name

        try:
            if ext == ".py":
                cmd = ["python3", "-u", temp_path]
            elif ext == ".sh":
                cmd = ["bash", temp_path]
            elif ext == ".js":
                cmd = ["node", temp_path]
            else:
                cmd = ["python3", "-u", temp_path]

            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=safe_env
            )
            stdout = proc.stdout.strip()
            stderr = proc.stderr.strip()
            ret_code = proc.returncode

            output = []
            if stdout:
                output.append(stdout)
            if stderr:
                output.append(f"[STDERR] " + stderr)
            if not stdout and not stderr:
                output.append(f"(Execution succeeded with exit code {ret_code}, no output)")
            return "\n".join(output)
        except subprocess.TimeoutExpired:
            return f"Execution Error: Code execution timed out after {timeout} seconds."
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
    except Exception as e:
        return f"Execution Error: {str(e)}"

def create_default_registry() -> ToolRegistry:
    """Instantiate and populate the ToolRegistry with all 18 standard built-in tools."""
    registry = ToolRegistry()
    registry.register(shell)
    # Register shell_execute alias for tests/diagnostics
    from octopussy.tools.base import ToolDefinition
    if hasattr(shell, "_tool_def"):
        shell_def = shell._tool_def
        registry.register(ToolDefinition(
            name="shell_execute",
            func=shell_def.func,
            description=shell_def.description,
            parameters=shell_def.parameters,
            risk="dangerous",
        ))
    registry.register(file_read)
    registry.register(file_write)
    registry.register(file_list)
    registry.register(calculator)
    registry.register(python_repl)
    registry.register(http_request)
    registry.register(json_processor)
    registry.register(regex_search)
    registry.register(system_self_diagnose)
    registry.register(wiki_search)
    registry.register(wiki_write)
    registry.register(web_search)
    registry.register(web_fetch)
    registry.register(code_sandbox)
    registry.register(create_agent)
    registry.register(csv_query)
    registry.register(git_status)
    registry.register(env_var)
    registry.register(llm_generate)
    return registry
