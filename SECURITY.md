# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 2.x     | ✅        |
| 1.x     | ❌        |
| < 1.0   | ❌        |

## Reporting a vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, use GitHub's private vulnerability reporting:
**Security → Report a vulnerability** on
<https://github.com/ms1963/octopussy_learn/security/advisories/new>,
or contact the maintainer ([@ms1963](https://github.com/ms1963)) privately.

Please include:

- A description of the issue and its potential impact
- Steps to reproduce (proof of concept, affected command, configuration)
- Affected version / commit and environment (OS, Python version, LLM provider)

You can expect an acknowledgement within a few days. Once the issue is confirmed, a fix will be prepared
and released, and you will be credited unless you prefer to remain anonymous.

## Security notes for operators

Octopussy runs autonomous agents that can call tools, MCP servers, and external LLM APIs. When deploying it:

- Keep API keys and tokens (`OPENROUTER_API_KEY`, `TELEGRAM_BOT_TOKEN`, `SMTP_PASSWORD`, ...) in
  environment variables or a secrets manager — never commit them to `config.yaml` or JSON config files.
- The web dashboard (port `8080`) has **no authentication** and binds to `0.0.0.0` by default. Start it with
  `ui --host 127.0.0.1`, or put a reverse proxy with authentication and TLS in front of it. Do not expose it,
  or an MCP server started with `--host 0.0.0.0`, to untrusted networks.
- Tool permissions changed in the dashboard apply to the whole server and are lost on restart. Use
  `harness.deny_tools` in `octopussy.json` for permanent rules.
- The RBAC and token budget modules in `octopussy/security/` are not applied to web UI or CLI agent runs, and the
  `security` blocks in `octopussy.json` / `config.yaml` are not read by the agent runtime. Set spending limits at
  your LLM provider.
- Only install skills, extensions and MCP servers from sources you trust.

## Guardrails in the agent harness (2.0)

Every agent run (single agent and every member of a team) goes through `octopussy/security/harness.py`.
Configuration and CLI offer no way to switch it off; only code can build a harness without guardrails
(`AgentHarness.unsafe_without_guardrails()`, logs a warning, meant for tests). It applies these layers:

| Layer | What it does |
|-------|--------------|
| Input guardrails | Checks the task for prompt injection and secrets before the model sees it. |
| Tool policy | Allowlist per agent, `deny_tools`, risk levels `safe` / `moderate` / `dangerous`, `max_tool_calls` per run. |
| Human approval | Tools above `max_risk` run only after an approver says yes. Without an approver they are refused. |
| Secret-exfiltration check | Arguments that contain keys or tokens are blocked for every tool that is not `safe`. |
| Output handling | Tool output gets truncated to `max_output_chars` and wrapped as untrusted data; the model is told not to follow instructions inside it. Messages between agents get the same treatment. |

Further rules:

- **MCP:** only revision 2026-07-28. The HTTP server needs a bearer key (`OCTOPUSSY_ADMIN_KEY` or keys from the
  AuthManager), binds to `127.0.0.1` by default and hides dangerous tools from non-admin callers. Output of remote
  MCP tools counts as untrusted.
- **Polyglot tools:** started without a shell (argument list only), with a scrubbed environment (no API keys),
  a timeout and an output limit. A fingerprint of `tool.json` and the program detects changes after loading.
- **Tool-call parsing:** arguments get parsed as JSON or Python literals (`ast.literal_eval`); Octopussy never
  evaluates code from model output.
- **Skills:** `run_skill_script` has risk `dangerous` and stays off unless `learning.allow_scripts` is set.
  Self-learned skills land in quarantine (`data/skills/_pending`), pass injection and secret checks and become
  active only after `octopussy skills approve <name>`, which repeats the checks.

Keep `learning.auto_approve: false` and do not raise `harness.max_risk` to `dangerous` in production.
