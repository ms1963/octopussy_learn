"""
Agent Skills in the format of https://agentskills.io/specification.

A skill is a folder whose name equals the skill name::

    pdf-summary/
      SKILL.md        YAML frontmatter (name, description, license,
                      compatibility, metadata, allowed-tools) + Markdown body
      scripts/        optional executable code
      references/     optional documentation, loaded on demand
      assets/         optional templates, data

Progressive disclosure, as the specification describes it:

1. Catalogue: only ``name`` and ``description`` of every skill go into the
   system prompt (``SkillLibrary.catalog_prompt``).
2. Activation: the model calls the tool ``activate_skill`` and receives the
   Markdown body.
3. Resources: ``read_skill_resource`` returns one file of the skill folder;
   ``run_skill_script`` runs a file from ``scripts/`` (risk "dangerous", so
   the harness asks for approval).

Security:
- strict validation of the frontmatter (the rules of ``skills-ref validate``);
- resource paths stay inside the skill folder (no ``..``, no symlinks out);
- scripts run without a shell, in the skill folder, with a scrubbed
  environment, a timeout and an output limit, and only while the folder
  still matches the fingerprint taken at load time;
- ``allowed-tools`` narrows the tools of the run after activation, it never
  grants a tool the harness policy would refuse;
- self-learned skills live in a quarantine folder until approved
  (``octopussy.skills.learning``).
"""

import json
import logging
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from octopussy.tools.base import ToolDefinition

logger = logging.getLogger("octopussy.skills")

SKILL_FILE = "SKILL.md"
NAME_MAX = 64
DESCRIPTION_MAX = 1024
COMPATIBILITY_MAX = 500
MAX_SKILL_BYTES = 256 * 1024
MAX_RESOURCE_CHARS = 40_000
SCRIPT_TIMEOUT_SEC = 60
ALLOWED_FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_FRONTMATTER_RE = re.compile(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)(.*)$", re.DOTALL)
_INTERPRETERS = {".py": ["python3"], ".sh": ["bash"], ".js": ["node"], ".mjs": ["node"], ".rb": ["ruby"]}
TRUST_LEVELS = ("bundled", "user", "learned")


class SkillError(ValueError):
    """A skill folder does not follow the Agent Skills specification."""


# ---------------------------------------------------------------------------
# Frontmatter
# ---------------------------------------------------------------------------

def _yaml_load(text: str) -> Any:
    try:
        import yaml  # PyYAML, optional
        return yaml.safe_load(text)
    except ImportError:
        return _mini_yaml(text)


def _scalar(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        try:
            return json.loads(v)
        except ValueError:
            return v[1:-1]
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    return v


def _mini_yaml(text: str) -> Dict[str, Any]:
    """
    The YAML subset SKILL.md frontmatter needs, for installations without
    PyYAML: top-level ``key: value``, folded/literal blocks (``>``, ``|``)
    and one nested mapping level (``metadata``). Values stay strings.
    """
    data: Dict[str, Any] = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        if line[0].isspace():
            raise SkillError(f"unexpected indentation in frontmatter: {line.strip()!r}")
        if ":" not in line:
            raise SkillError(f"invalid frontmatter line: {line!r}")
        key, rest = line.split(":", 1)
        key, rest = key.strip(), rest.strip()
        i += 1
        block = []
        while i < len(lines) and (not lines[i].strip() or lines[i][0].isspace()):
            block.append(lines[i])
            i += 1
        if rest in (">", "|", ">-", "|-"):
            body = [b.strip() for b in block]
            data[key] = (" " if rest.startswith(">") else "\n").join(body).strip()
        elif rest == "" and block:
            sub: Dict[str, str] = {}
            for b in block:
                if not b.strip():
                    continue
                if ":" not in b:
                    raise SkillError(f"invalid nested line: {b.strip()!r}")
                k, v = b.split(":", 1)
                sub[k.strip()] = _scalar(v)
            data[key] = sub
        else:
            data[key] = _scalar(rest)
    return data


def split_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    m = _FRONTMATTER_RE.match(text.lstrip("\ufeff"))
    if not m:
        raise SkillError("SKILL.md must start with YAML frontmatter between '---' lines")
    try:
        data = _yaml_load(m.group(1))
    except SkillError:
        raise
    except Exception as e:  # yaml.YAMLError and friends
        raise SkillError(f"invalid YAML frontmatter: {e}") from None
    if not isinstance(data, dict):
        raise SkillError("frontmatter must be a mapping")
    return data, m.group(2)


def validate_frontmatter(data: Dict[str, Any], dir_name: Optional[str] = None) -> List[str]:
    """Problems of a frontmatter mapping (empty list = valid)."""
    errors: List[str] = []
    unknown = sorted(set(data) - ALLOWED_FIELDS)
    if unknown:
        errors.append(f"unknown frontmatter fields: {', '.join(unknown)}")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        errors.append("name is required")
    else:
        if len(name) > NAME_MAX:
            errors.append(f"name longer than {NAME_MAX} characters")
        if not _NAME_RE.match(name):
            errors.append("name may only contain a-z, 0-9 and single hyphens, not at the start or end")
        if dir_name is not None and name != dir_name:
            errors.append(f"name '{name}' must match the folder name '{dir_name}'")
    desc = data.get("description")
    if not isinstance(desc, str) or not desc.strip():
        errors.append("description is required")
    elif len(desc) > DESCRIPTION_MAX:
        errors.append(f"description longer than {DESCRIPTION_MAX} characters")
    comp = data.get("compatibility")
    if comp is not None and (not isinstance(comp, str) or not 1 <= len(comp) <= COMPATIBILITY_MAX):
        errors.append(f"compatibility must be 1-{COMPATIBILITY_MAX} characters")
    lic = data.get("license")
    if lic is not None and not isinstance(lic, str):
        errors.append("license must be a string")
    meta = data.get("metadata")
    if meta is not None and (not isinstance(meta, dict) or
                             not all(isinstance(k, str) and isinstance(v, str) for k, v in meta.items())):
        errors.append("metadata must map strings to strings")
    tools = data.get("allowed-tools")
    if tools is not None and not isinstance(tools, str):
        errors.append("allowed-tools must be a space-separated string")
    return errors


# ---------------------------------------------------------------------------
# Skill
# ---------------------------------------------------------------------------

@dataclass
class Skill:
    name: str
    description: str
    body: str
    path: Path
    license: Optional[str] = None
    compatibility: Optional[str] = None
    metadata: Dict[str, str] = field(default_factory=dict)
    allowed_tools: Optional[List[str]] = None
    trust: str = "user"
    fingerprint: str = ""

    @classmethod
    def load(cls, folder: str, trust: str = "user") -> "Skill":
        path = Path(folder).resolve()
        f = path / SKILL_FILE
        if not f.is_file():
            raise SkillError(f"{path}: {SKILL_FILE} missing")
        if f.stat().st_size > MAX_SKILL_BYTES:
            raise SkillError(f"{f}: larger than {MAX_SKILL_BYTES} bytes")
        data, body = split_frontmatter(f.read_text(encoding="utf-8"))
        errors = validate_frontmatter(data, path.name)
        if errors:
            raise SkillError(f"{path.name}: " + "; ".join(errors))
        tools = data.get("allowed-tools")
        from octopussy.tools.polyglot import fingerprint_dir
        return cls(
            name=data["name"], description=data["description"].strip(), body=body.strip(), path=path,
            license=data.get("license"), compatibility=data.get("compatibility"),
            metadata=dict(data.get("metadata") or {}),
            allowed_tools=tools.split() if isinstance(tools, str) and tools.strip() else None,
            trust=trust, fingerprint=fingerprint_dir(str(path)),
        )

    def resources(self) -> List[str]:
        """Relative paths of all files besides SKILL.md (for the model)."""
        out = []
        for p in sorted(self.path.rglob("*")):
            if p.is_file() and p.name != SKILL_FILE and "__pycache__" not in p.parts:
                out.append(p.relative_to(self.path).as_posix())
        return out[:200]

    def resolve(self, rel: str) -> Path:
        """Path of a file inside the skill folder; raises on escape attempts."""
        if not isinstance(rel, str) or not rel or rel.startswith(("/", "\\")) or ".." in Path(rel).parts:
            raise SkillError(f"invalid resource path {rel!r}")
        target = (self.path / rel).resolve()
        if self.path not in target.parents:
            raise SkillError(f"resource {rel!r} lies outside the skill folder")
        if not target.is_file():
            raise SkillError(f"resource {rel!r} not found in skill '{self.name}'")
        return target

    def to_markdown(self) -> str:
        return render_skill_md(self.name, self.description, self.body, self.license, self.compatibility,
                               self.metadata, self.allowed_tools)


def _yaml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)  # a JSON string is a valid YAML scalar


def render_skill_md(name: str, description: str, body: str, license: Optional[str] = None,
                    compatibility: Optional[str] = None, metadata: Optional[Dict[str, str]] = None,
                    allowed_tools: Optional[List[str]] = None) -> str:
    lines = ["---", f"name: {name}", f"description: {_yaml_str(description)}"]
    if license:
        lines.append(f"license: {_yaml_str(license)}")
    if compatibility:
        lines.append(f"compatibility: {_yaml_str(compatibility)}")
    if metadata:
        lines.append("metadata:")
        lines += [f"  {k}: {_yaml_str(str(v))}" for k, v in sorted(metadata.items())]
    if allowed_tools:
        lines.append(f"allowed-tools: {_yaml_str(' '.join(allowed_tools))}")
    lines += ["---", "", body.strip(), ""]
    return "\n".join(lines)


def validate_skill_dir(folder: str) -> List[str]:
    """Like ``skills-ref validate``: list of problems, empty when valid."""
    try:
        Skill.load(folder)
        return []
    except SkillError as e:
        return [str(e)]


# ---------------------------------------------------------------------------
# Library
# ---------------------------------------------------------------------------

def _scrubbed_env(cwd: str) -> Dict[str, str]:
    keep = ("PATH", "LANG", "LC_ALL", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env["HOME"] = cwd
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class SkillLibrary:
    """
    All skills an agent may use, loaded from folders. ``dirs`` maps each
    folder to a trust level (bundled, user, learned).
    """

    def __init__(self, dirs: Optional[Iterable[Any]] = None, allow_scripts: bool = True):
        self.skills: Dict[str, Skill] = {}
        self.errors: List[str] = []
        self.allow_scripts = allow_scripts
        self._dirs: List[Tuple[str, str]] = []
        for d in dirs or []:
            if isinstance(d, (tuple, list)):
                self._dirs.append((str(d[0]), d[1]))
            else:
                self._dirs.append((str(d), "user"))
        self.reload()

    def add_dir(self, folder: str, trust: str = "user") -> None:
        self._dirs.append((str(folder), trust))
        self.reload()

    def reload(self) -> None:
        self.skills, self.errors = {}, []
        for base, trust in self._dirs:
            root = Path(base)
            if not root.is_dir():
                continue
            candidates = [root] if (root / SKILL_FILE).is_file() else sorted(
                p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))
                and (p / SKILL_FILE).is_file())
            for cand in candidates:
                try:
                    skill = Skill.load(str(cand), trust)
                except SkillError as e:
                    self.errors.append(str(e))
                    continue
                if skill.name in self.skills:
                    self.errors.append(f"{cand}: duplicate skill name '{skill.name}', first one kept")
                    continue
                self.skills[skill.name] = skill
        for err in self.errors:
            logger.warning("skill not loaded: %s", err)

    def get(self, name: str) -> Optional[Skill]:
        return self.skills.get(name)

    def names(self) -> List[str]:
        return sorted(self.skills)

    def catalog_prompt(self) -> str:
        """Level 1 of progressive disclosure: name and description per skill."""
        if not self.skills:
            return ""
        items = "\n".join(
            f'<skill name="{s.name}" trust="{s.trust}">{s.description}</skill>'
            for s in sorted(self.skills.values(), key=lambda s: s.name))
        return ("Skills (Agent Skills format). When a task matches a skill's description, call the tool "
                "activate_skill with its name first and follow the returned instructions.\n"
                f"<available_skills>\n{items}\n</available_skills>")

    def tool_names(self) -> List[str]:
        names = ["activate_skill", "read_skill_resource"]
        if self.allow_scripts:
            names.append("run_skill_script")
        return names

    # -- the tools ------------------------------------------------------
    def activate(self, name: str) -> str:
        skill = self._require(name)
        res = skill.resources()
        listing = ("\n\nFiles of this skill (read with read_skill_resource):\n" + "\n".join(f"- {r}" for r in res)
                   if res else "")
        tools = f"\nTools of this skill: {' '.join(skill.allowed_tools)}" if skill.allowed_tools else ""
        return f'<skill name="{skill.name}" trust="{skill.trust}">\n{skill.body}{listing}{tools}\n</skill>'

    def read_resource(self, name: str, path: str) -> str:
        skill = self._require(name)
        target = skill.resolve(path)
        text = target.read_text(encoding="utf-8", errors="replace")
        if len(text) > MAX_RESOURCE_CHARS:
            text = text[:MAX_RESOURCE_CHARS] + f"\n...[truncated to {MAX_RESOURCE_CHARS} chars]"
        return text

    def run_script(self, name: str, script: str, args: Optional[List[str]] = None, stdin: str = "") -> str:
        if not self.allow_scripts:
            raise SkillError("skill scripts are disabled")
        skill = self._require(name)
        if not script.startswith("scripts/"):
            raise SkillError("only files below scripts/ can run")
        target = skill.resolve(script)
        from octopussy.tools.polyglot import fingerprint_dir
        if fingerprint_dir(str(skill.path)) != skill.fingerprint:
            raise SkillError(f"files of skill '{name}' changed since loading; reload and review them")
        args = [str(a) for a in (args or [])]
        interp = _INTERPRETERS.get(target.suffix.lower())
        if interp:
            argv = interp + [str(target)] + args
        elif os.access(target, os.X_OK):
            argv = [str(target)] + args
        else:
            raise SkillError(f"no interpreter known for {script}")
        try:
            proc = subprocess.run(argv, cwd=str(skill.path), input=stdin, capture_output=True, text=True,
                                  timeout=SCRIPT_TIMEOUT_SEC, env=_scrubbed_env(str(skill.path)))
        except subprocess.TimeoutExpired:
            raise SkillError(f"script timed out after {SCRIPT_TIMEOUT_SEC} s") from None
        out = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
        out = out[:MAX_RESOURCE_CHARS]
        if proc.returncode != 0:
            raise SkillError(f"exit {proc.returncode}\n{out}")
        return out

    def _require(self, name: str) -> Skill:
        skill = self.skills.get(name)
        if skill is None:
            raise SkillError(f"unknown skill '{name}'. Known: {', '.join(self.names()) or 'none'}")
        return skill

    def tools_for_run(self, on_activate: Optional[Callable[[Skill], None]] = None) -> List[ToolDefinition]:
        """Tool definitions for one agent run (bound to ``on_activate``)."""
        if not self.skills:
            return []
        names_enum = self.names()

        def activate_skill(name: str) -> str:
            text = self.activate(name)
            if on_activate:
                on_activate(self.skills[name])
            return text

        defs = [
            ToolDefinition(
                name="activate_skill",
                description="Load the full instructions of a skill from <available_skills>. "
                            "Call it before working on a task that matches the skill's description.",
                parameters={"type": "object", "properties": {
                    "name": {"type": "string", "enum": names_enum, "description": "Skill name"}},
                    "required": ["name"], "additionalProperties": False},
                func=activate_skill, risk="safe", source="skills",
            ),
            ToolDefinition(
                name="read_skill_resource",
                description="Read one file (references/, assets/, scripts/) of a skill, path relative "
                            "to the skill folder, e.g. references/REFERENCE.md.",
                parameters={"type": "object", "properties": {
                    "name": {"type": "string", "enum": names_enum, "description": "Skill name"},
                    "path": {"type": "string", "description": "Relative file path inside the skill"}},
                    "required": ["name", "path"], "additionalProperties": False},
                func=lambda name, path: self.read_resource(name, path), risk="safe", source="skills",
            ),
        ]
        if self.allow_scripts:
            defs.append(ToolDefinition(
                name="run_skill_script",
                description="Run a script from the scripts/ folder of a skill (no shell). Needs approval.",
                parameters={"type": "object", "properties": {
                    "name": {"type": "string", "enum": names_enum, "description": "Skill name"},
                    "script": {"type": "string", "description": "Path such as scripts/check.py"},
                    "args": {"type": "array", "items": {"type": "string"}, "description": "Command-line arguments"},
                    "stdin": {"type": "string", "description": "Text for standard input"}},
                    "required": ["name", "script"], "additionalProperties": False},
                func=lambda name, script, args=None, stdin="": self.run_script(name, script, args, stdin),
                risk="dangerous", untrusted_output=True, source="skills",
            ))
        return defs


__all__ = [
    "Skill", "SkillLibrary", "SkillError", "split_frontmatter", "validate_frontmatter",
    "validate_skill_dir", "render_skill_md", "SKILL_FILE", "TRUST_LEVELS",
]
