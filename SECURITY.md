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
- The web dashboard (port `8080`) requires an API key login (`security.require_login`, default on) and binds to
  `127.0.0.1` by default. Keys are stored only as SHA-256 digests in `<data_dir>/auth/users.json` (mode 0600);
  the login cookie is HMAC-signed, HttpOnly and `SameSite=Strict`. The dashboard speaks plain HTTP: put a TLS
  reverse proxy in front of it before you use `--host 0.0.0.0`. Keep `<data_dir>/auth/` private.
- With `security.enforce_rbac` users of role `user` cannot reach admin endpoints (users, MCP servers, tool
  permissions, global LLM settings, scheduler, channels) and may only run tools up to `security.user_max_risk`.
  The same limit applies to the scheduler, the channel listeners and the inbound webhook.
- Token budgets (`security.per_user_token_budget`, `global_token_budget`, `budget_period`) are enforced for every
  LLM call of web UI, CLI, scheduler, listeners and webhook. Still set a spending limit at your LLM provider.
- The inbound webhook only starts with a secret and rejects requests without a valid HMAC signature. Telegram
  and e-mail listeners answer only senders in `allowed_chat_ids` / `allowed_senders` (empty = nobody).
- Tool permissions changed in the dashboard are persisted in `<data_dir>/state/tool_permissions.json`.
  `harness.deny_tools` in the configuration applies in addition.
- `security.allowed_domains` restricts the hosts `http_request`, `web_fetch` and `web_search` may contact.
- Plugins in `plugins/` are Python code executed with the rights of the Octopussy process. Set
  `plugins_enabled: false` if you do not use them.
- Only install skills, extensions and MCP servers from sources you trust.

## Guardrails in the agent harness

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
- **Tool-call parsing:** `Action:` lines, tag formats (`<tool ...>`, `<tool_call>`, `<function=...>`, `<invoke>`) and
  native Ollama `tool_calls` are parsed as data: arguments as JSON or Python literals (`ast.literal_eval`). Octopussy
  never evaluates code from model output, and every parsed call passes the harness like any other.
- **Scheduler history:** `<data_dir>/scheduler/history.jsonl` stores full task results (up to 20000 characters per
  run, last 500 runs). Treat it like the sessions: it may contain personal data.
- **Skills:** `run_skill_script` has risk `dangerous` and stays off unless `learning.allow_scripts` is set.
  Self-learned skills land in quarantine (`data/skills/_pending`), pass injection and secret checks and become
  active only after `octopussy skills approve <name>`, which repeats the checks.

Keep `learning.auto_approve: false` and do not raise `harness.max_risk` to `dangerous` in production.
