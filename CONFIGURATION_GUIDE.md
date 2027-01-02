# Octopussy Agentic AI Platform — Configuration & Extension Manual

## Contents
1. [Where settings come from](#1-where-settings-come-from)
2. [`octopussy.json`](#2-octopussyjson)
3. [LLM providers](#3-llm-providers)
4. [Jev](#4-jev)
5. [MCP](#5-mcp)
6. [Harness](#6-harness)
7. [Tools](#7-tools)
8. [Agent Skills and self-learning](#8-agent-skills-and-self-learning)
9. [Channels, listeners, inbound webhook, scheduler](#9-channels-listeners-inbound-webhook-scheduler)
10. [Web UI: login, users, API, appearance](#10-web-ui-login-users-api-appearance)
11. [Code layout and tests](#11-code-layout-and-tests)
12. [Data folder, persistence, plugins, Docker](#12-data-folder-persistence-plugins-docker)

---

## 1. Where settings come from

From highest to lowest priority:

1. Web UI session settings (`Cmd+L` / `Ctrl+L`) — LLM only.
2. Environment variables.
3. The configuration file: `-c <file>`, else `OCTOPUSSY_CONFIG`, else `octopussy.json` in the current folder. JSON or YAML.
4. Built-in defaults.

A `.env` file is not loaded by Python itself. `docker compose` reads it only to fill `${...}` in the compose files.

`config.yaml` in the repository is loaded only when you pass it (`-c config.yaml` or `OCTOPUSSY_CONFIG=config.yaml`). Both files use the same loader: every section described below works in both, in JSON or YAML. Keys may also sit inside a `system` block (`system.data_dir`, `system.plugins_dir`, `system.log_level`, ...).

Values can refer to environment variables: `"${NAME}"` or `"${NAME:default}"`. A value that is only an unset reference becomes empty, so a key never has to be written into the file.

Relative paths in the file are resolved against the folder of the file, not against the current folder. An invalid value (for example `workflows.default_engine: "magic"` or `security.budget_period: "weekly"`) stops the start with an error.

---

## 2. `octopussy.json`

These are the keys the loader reads (all optional):

```json
{
  "data_dir": "data",
  "plugins_dir": "plugins",
  "plugins_enabled": true,
  "log_level": "INFO",
  "llm": {
    "provider": "openrouter",
    "model": "openai/gpt-5.4-mini",
    "base_url": "https://openrouter.ai/api/v1",
    "api_key": null,
    "fallback_provider": "ollama",
    "fallback_model": "qwen2.5:3b",
    "fallback_base_url": "http://localhost:11434",
    "fallback_api_key": null,
    "temperature": 0.7,
    "max_tokens": 2048
  },
  "jev": { "enabled": true },
  "mcp": { "enabled": true, "servers": [] },
  "harness": { "max_risk": "moderate", "deny_tools": [], "max_tool_calls": 25, "max_output_chars": 20000 },
  "learning": { "enabled": true, "auto_approve": false, "allow_scripts": false },
  "tools_dirs": ["tools"],
  "skills_dirs": ["skills"],
  "resilience": {
    "circuit_breaker": { "failure_threshold": 3, "recovery_time": 30 },
    "backoff": { "max_retries": 1, "base_delay": 0.5, "max_delay": 10, "exponential_factor": 2, "jitter": true, "retry_on": [] },
    "rate_limiter": { "max_requests": 120, "window_seconds": 60 }
  },
  "memory": { "wiki_dir": "", "auto_synthesis": true, "working_memory": { "max_turns": 30 }, "sessions_dir": "" },
  "workflows": { "default_engine": "react", "max_iterations": 8, "max_plan_steps": 5, "max_agents": 8,
                 "parallel_workers": 4, "max_rounds": 6, "max_delegations": 12, "max_seconds": 600 },
  "channels": {
    "webhook": { "enabled": false, "bind_host": "127.0.0.1", "port": 8088, "path": "/webhook",
                 "secret": "${OCTO_WEBHOOK_SECRET}", "outbound_url": null },
    "telegram": { "enabled": false, "bot_token": "${TELEGRAM_BOT_TOKEN}", "poll_interval": 2, "allowed_chat_ids": [] },
    "email": { "enabled": false, "smtp_host": null, "smtp_port": 587, "imap_host": null, "imap_port": 993,
               "username": null, "password": "${SMTP_PASSWORD}", "from_addr": null, "poll_interval": 30,
               "allowed_senders": [] },
    "poll_adapters": []
  },
  "scheduler": { "enabled": true, "persistence_path": "", "tick_interval": 1.0, "timezone": "" },
  "security": {
    "require_login": true, "secret_key": "${OCTO_SECRET_KEY}", "session_hours": 12,
    "enforce_rbac": true, "user_max_risk": "moderate",
    "per_user_token_budget": 100000, "global_token_budget": 1000000, "budget_period": "monthly",
    "redact_pii": true, "max_input_chars": 50000, "allowed_domains": []
  }
}
```

| Section | What it controls |
|---|---|
| `data_dir` | Folder for all runtime data (see [section 12](#12-data-folder-persistence-plugins-docker)); `OCTOPUSSY_DATA_DIR` wins |
| `resilience` | Every LLM call: circuit breaker per provider, retries with backoff (`retry_on`: exception class names, empty = all), rate limit (`max_requests: 0` = none) |
| `memory` | Wiki folder (empty = `<data_dir>/wiki`), `INDEX.md` refresh, turns of a session sent as context, sessions folder |
| `workflows` | Agent used by web UI, `run`, `agent`, scheduler and channels (`react` or `plan_execute`), step limits, defaults and maximum size of `octopussy team` |
| `channels` | Inbound webhook, Telegram and e-mail listeners ([section 9](#9-channels-listeners-inbound-webhook-scheduler)) |
| `scheduler` | On/off, file of the persisted tasks, tick, time zone of "at 16:00" / "daily 08:00" (empty = system time zone) |
| `security` | Login, roles, token budgets, PII redaction, input size, hosts the network tools may reach ([section 10](#10-web-ui-login-users-api-appearance)) |

The older key names of `config.yaml` are understood as well: `memory.wiki.root_path`, `security.token_budget_default` / `token_budget_global`, `scheduler.engine_enabled`, `subagent_limit` (= `workflows.max_agents`), `workflows.coordinator.parallel_workers`, `redact_pii_and_secrets`. `security.enable_guardrails: false` is ignored with a warning.

Do not put API keys into the file; use environment variables.

Keys that Octopussy does not read, keys without effect and literal secrets are logged as warnings when the file is loaded. A stdio MCP server starts in the folder of the config file; set `cwd` on the server entry (relative to that folder) to change it.

---

## 3. LLM providers

| `provider` | Key variable | Default URL / note |
|---|---|---|
| `openrouter` | `OPENROUTER_API_KEY` | `https://openrouter.ai/api/v1` |
| `ollama` | – (`OLLAMA_API_KEY` optional) | `http://localhost:11434` |
| `lmstudio` | – | `http://localhost:1234/v1` |
| `llamacpp` | – | `http://localhost:8080/v1` |
| `mlx` | – | `http://localhost:8080/v1` |
| `openai` | `OPENAI_API_KEY` | `https://api.openai.com/v1` |
| `anthropic` | `ANTHROPIC_API_KEY` | `https://api.anthropic.com/v1` |
| `groq` | `GROQ_API_KEY` | `https://api.groq.com/openai/v1` |
| `gemini` | `GEMINI_API_KEY` | Google's OpenAI-compatible endpoint |
| `azure` | `AZURE_OPENAI_API_KEY` (`AZURE_OPENAI_API_VERSION`) | `base_url` required: `https://<resource>.openai.azure.com/openai/deployments/<deployment>` |
| `aws` | `AWS_BEARER_TOKEN_BEDROCK` | Bedrock's OpenAI-compatible endpoint, default region `us-east-1` |
| `generic_openai` | optional | `base_url` required (vLLM, LocalAI, other OpenAI-compatible servers) |
| `generic_anthropic` | key required | `base_url` required |

Without `llm.model` the provider's default model is used (shown by `configure-llm --list-providers`).

Ollama is called with a context window of 16384 tokens (`OLLAMA_NUM_CTX` changes it), because Ollama cuts longer prompts without an error.

Reasoning models (for example `muse-glimmer-1.5`, `qwen3`, `deepseek-r1`) think before every answer, which can take minutes on local hardware. Octopussy therefore sends `"think": false` to Ollama. `OLLAMA_THINK=true` turns thinking on, `OLLAMA_THINK=default` leaves the choice to the model. `<think>...</think>` text in an answer is removed.

Tool calls: the agent asks for `Action: {"tool": ..., "arguments": {...}}`. Models trained on their own tool format often write tags instead, such as `<tool name="calculator">{"expression": "5*7"}</tool>`, `<tool-name="calculator">("expression": "5*7")</tool>`, `<tool_call>{...}</tool_call>`, `<function=calculator>{...}</function>` or `<invoke name="...">` with `<parameter>` elements, also with typographic quotes. These are recognised and executed as well, and native Ollama `tool_calls` are read too. The tool `llm_generate` (a second, nested LLM call) is hidden from the agent unless `allowed_tools` names it, so models write stories and other text themselves.

Examples for provider pairs are in `examples/llm_configs/`. You can also generate a file:

```bash
python3 -m octopussy.cli configure-llm --list-providers
python3 -m octopussy.cli configure-llm --primary ollama --primary-model qwen2.5:3b --output my.json
python3 -m octopussy.cli -c my.json doctor
```

`--output` overwrites the target file; its default is `octopussy.json`.

### Your own OpenAI-compatible server (no code needed)

```bash
export OCTO_LLM_PROVIDER=generic_openai
export OCTO_LLM_BASE_URL=http://localhost:8000/v1
export OCTO_LLM_MODEL=<model name on that server>
```

### Environment variables

| Variable | Purpose |
|---|---|
| `OCTO_LLM_PROVIDER`, `OCTO_LLM_MODEL` | Primary provider and model |
| `OCTO_LLM_API_KEY` | Primary key (for `openrouter`, `OPENROUTER_API_KEY` wins) |
| `OCTO_LLM_BASE_URL` | Primary URL for any provider |
| `OPENROUTER_BASE_URL`, `OLLAMA_BASE_URL` | Provider-specific URL |
| `OCTO_FALLBACK_PROVIDER`, `OCTO_FALLBACK_MODEL`, `OCTO_FALLBACK_API_KEY` | Fallback (`none` disables it) |
| `OCTO_TEMPERATURE`, `OCTO_MAX_TOKENS` | Generation settings |
| `OCTO_LLM_TIMEOUT` | Request timeout in seconds (`OLLAMA_TIMEOUT`, `OPENROUTER_TIMEOUT` win for those providers) |
| `OCTO_LLM_STATUS_TIMEOUT` | Timeout of the status check (default 0.8) |
| `OLLAMA_THINK` | `false` (default), `true` or `default`: thinking of reasoning models in Ollama |
| `OLLAMA_NUM_CTX` | Context window for Ollama in tokens (default 16384) |

Rules:
- The file's `base_url` is used only for the file's own provider.
- `fallback_base_url` defaults to the Ollama address. Set it in the file if the fallback is not Ollama.
- A provider key is never sent to another vendor.
- The fallback is a second **real** provider. If both fail, you get the error.

---

## 4. Jev

Jev is the decision model `typesafe/jev-1.16`, called through the OpenRouter Decisions API. It returns a routing **hint** with a confidence. It never executes a tool or replaces the agent. Refusals and errors mean "no hint". The web UI and `run` ask for the hint; `agent` and `team` do not.

| File key (`jev`) | Variable | Default |
|---|---|---|
| `enabled` | `OCTO_JEV_ENABLED` | `true` |
| `base_url` | `OCTO_JEV_BASE_URL` | `https://openrouter.ai/api/v1` |
| `model` | `OCTO_JEV_MODEL` | `typesafe/jev-1.16` |
| `api_key_env` | – (`OCTO_JEV_API_KEY` is also accepted) | `OPENROUTER_API_KEY` |
| `timeout` | `OCTO_JEV_TIMEOUT` | `10.0` |

The older keys `mode`, `confidence_threshold`, `temperature_scaling`, `calibration_window` and `fast_path_intents` are still parsed for compatibility but do not make Jev act on its own.

---

## 5. MCP

Octopussy speaks MCP revision **2026-07-28** only. Servers that need the old `initialize` handshake do not connect.

```json
"mcp": {
  "enabled": true,
  "servers": [
    { "name": "polyglot-examples", "transport": "stdio",
      "command": ["python3", "-m", "octopussy.mcp", "--tools-dir", "examples/polyglot_tools"] },
    { "name": "remote", "transport": "http",
      "url": "https://mcp.example.com/mcp", "auth_token_env": "REMOTE_MCP_TOKEN", "timeout": 30 }
  ]
}
```

- `auth_token_env` names the variable that holds the bearer token.
- `env` (object) sets variables for a stdio server.
- Imported tools are called `<server name>__<tool>`. Their output counts as untrusted data.
- Check the connection: `python3 -m octopussy.cli tools --mcp`.

Octopussy as a server:

```bash
python3 -m octopussy.mcp --tools-dir examples/polyglot_tools                 # stdio
OCTOPUSSY_ADMIN_KEY=... python3 -m octopussy.mcp --http --port 8765          # HTTP on 127.0.0.1/mcp
```

Without `OCTOPUSSY_ADMIN_KEY` the HTTP server generates a key and prints it.

---

## 6. Harness

Every agent run passes through the harness. Configuration cannot switch the guardrails off.

- `max_risk` (`safe`, `moderate`, `dangerous`; default `moderate`): tools up to this level run directly, higher ones need approval. The CLI asks on the console; `agent --allow <tools>` restricts the run to an allow list. The web UI, the scheduler, the channel listeners and the webhook have no approver, so such calls are refused there.
- Roles (`security.enforce_rbac`, default on): runs of role `user` (web UI users, scheduler, Telegram/e-mail/webhook senders) may use tools only up to the lower of `max_risk` and `security.user_max_risk`, and never get an approver. Role `admin` (web UI admins, the local CLI) gets `max_risk`.
- `security.allowed_domains`: if not empty, `http_request`, `web_fetch` and `web_search` refuse every other host (`*.example.com` matches subdomains).
- Token budgets apply to every run: see [section 10](#10-web-ui-login-users-api-appearance).
- `deny_tools`: never available.
- `max_tool_calls`: limit per run.
- `max_output_chars`: longer tool output is truncated.

Details are in [SECURITY.md](SECURITY.md).

---

## 7. Tools

```bash
python3 -m octopussy.cli tools            # list local tools with their risk level
python3 -m octopussy.cli tools --schema   # with input schemas
```

### Polyglot tool (recommended, no change to Octopussy)

A folder with `tool.json` and a program in any language. It is found in every folder listed in `tools_dirs`:

```bash
python3 -m octopussy.cli tools new reverse_text --lang python    # or node, bash, c
```

Examples are in `examples/polyglot_tools/`.

### Built-in Python tool

Add the function to `octopussy/tools/builtin.py` and register it in `create_default_registry()`:

```python
from octopussy.tools.base import tool

@tool(name="km_to_miles", description="Convert kilometers to miles.", risk="safe")
def km_to_miles(km: float) -> float:
    return km * 0.621371

# inside create_default_registry():
#     registry.register(km_to_miles)
```

The input schema comes from the type hints. A tool that reads third-party content should set `untrusted_output=True`. A tool must call the real system and raise an error when it cannot.

---

## 8. Agent Skills and self-learning

A skill is a folder with a `SKILL.md` (format of [agentskills.io](https://agentskills.io)): YAML frontmatter with `name` (equal to the folder name) and `description`, followed by instructions. The agent sees name and description and loads the rest on demand.

```bash
python3 -m octopussy.cli skills list
python3 -m octopussy.cli skills show security-review
python3 -m octopussy.cli skills validate skills/security-review
python3 -m octopussy.cli skills pending
python3 -m octopussy.cli skills approve <name>    # or: reject <name>
```

- `learning.enabled`: the `agent` command may propose a new skill after a run.
- `learning.auto_approve`: keep `false`; proposals then wait in `data/skills/_pending`.
- `learning.allow_scripts`: allows skill scripts (risk `dangerous`, so approval is still needed).

Multi-agent teams are described in JSON or YAML; see `examples/teams/` and `octopussy team <file> "<task>"`.

---

## 9. Channels, listeners, inbound webhook, scheduler

### Sending

A channel can send only when it is configured; an unconfigured channel refuses to send.

| Channel | Required | Optional |
|---|---|---|
| Telegram | `channels.telegram.bot_token` or `TELEGRAM_BOT_TOKEN` | – |
| E-mail | `channels.email.smtp_host` or `SMTP_HOST` | `smtp_port`/`SMTP_PORT` (587), `username`/`SMTP_USER`, `password`/`SMTP_PASSWORD`, `from_addr`/`SMTP_FROM`, `imap_host`/`IMAP_HOST`, `imap_port`/`IMAP_PORT` |
| Webhook (outbound) | `channels.webhook.outbound_url` or `OCTO_WEBHOOK_URL` | `OCTO_WEBHOOK_SECRET`: header `X-Octopussy-Signature: sha256=<HMAC of the body>` |

### Answering incoming messages (listeners)

With `channels.telegram.enabled` (`OCTO_TELEGRAM_ENABLED=true`) or `channels.email.enabled` (`OCTO_EMAIL_ENABLED=true`) a background listener polls the channel (Telegram `getUpdates`, IMAP `UNSEEN`), runs the agent for each message and sends the answer back (e-mail with subject `Re: ...`).

- Only allowed senders get an answer: `telegram.allowed_chat_ids` (`OCTO_TELEGRAM_ALLOWED`, comma-separated) and `email.allowed_senders` (`OCTO_EMAIL_ALLOWED`; exact address, `*@example.com` or `*`). An empty list means **nobody**; other senders are logged and ignored.
- Each sender is a user of role `user` with its own token budget (`telegram:<chat id>`, `email:<address>`).
- If the agent fails, the sender gets a short failure notice; details stay in the log.
- Plugin channels listed in `channels.poll_adapters` are polled and answered the same way.

The listeners run inside `octopussy ui` (unless `--no-services`) and inside `octopussy serve` (services without the web console).

### Inbound webhook

With `channels.webhook.enabled` (`OCTO_WEBHOOK_ENABLED=true`) Octopussy listens on `bind_host:port` (default `127.0.0.1:8088`, `OCTO_WEBHOOK_HOST`, `OCTO_WEBHOOK_PORT`):

```bash
BODY='{"sender": "ci-bot", "text": "Summarize the wiki page ArchitecturePattern"}'
SIG="sha256=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$OCTO_WEBHOOK_SECRET" | cut -d' ' -f2)"
curl -s -X POST http://127.0.0.1:8088/webhook -H "X-Octopussy-Signature: $SIG" -d "$BODY"
# {"reply": "...", "status": "answered"}
```

- A secret is required (`channels.webhook.secret` / `OCTO_WEBHOOK_SECRET`); without it the webhook does not start. Requests without a valid signature get HTTP 401.
- `GET /health` answers without signature. Bodies over 1 MB get 413; an agent failure gets 503.
- With `outbound_url` the reply is also posted (signed) to that URL.
- The caller `sender` runs as `webhook:<sender>` with role `user` and its own budget.
- Use `0.0.0.0` only behind a TLS reverse proxy.

### Scheduler

- Runs inside `octopussy ui` and `octopussy serve` when `scheduler.enabled` is true.
- Tasks are saved in `scheduler.persistence_path` (default `<data_dir>/scheduler/tasks.json`) and loaded again on start.
- Agent tasks use the real LLM as user `scheduler` (role `user`, own budget) without an approver. Unknown actions are marked as failed.
- Every run is stored with its full result (up to 20000 characters) in `<data_dir>/scheduler/history.jsonl`; the last 500 runs are kept.
- Each due task runs in its own thread, so a long agent task does not hold up the others. A task that is still running is not started a second time.

What a task does:

| Type | Runs |
|---|---|
| `agent_task` | The agent with the **task description** as its instruction (required; stored as `action_payload.task`) |
| `system_diagnosis` | Self-diagnosis and repair |
| `wiki_index` | Rebuilds the wiki index |

When it runs:

| Schedule | Fields (API / CLI) | Example |
|---|---|---|
| Every N seconds | `trigger_type: "interval"`, `interval_seconds` / `--every` | every 3600 s |
| Once | `trigger_type: "once"`, `at` (`"16:00"` = next 16:00, or `"2027-01-05 16:00"`) or `execute_at` (epoch) / `--at` | at 16:00 |
| Every day | `trigger_type: "daily"`, `time_of_day` (`"08:00"`), optional `weekdays` (`[0,1,2,3,4]` or `"mon,tue"`; 0 = Monday) / `--daily`, `--days` | every day at 08:00 |
| On an event | `trigger_type: "event"`, `event_name` | when `trigger_event` is called |

Times are wall-clock times in `scheduler.timezone` (an IANA name such as `Europe/Berlin`; empty = the time zone of the computer running Octopussy). A daily task that was missed while Octopussy was not running is not repeated; it runs at its next time. A one-time task is paused after its run.

Web UI: open **⏰ Scheduler**, choose the type, write the task description, choose *Every N seconds*, *Once at a time* or *Every day at a time*, and press **+ Add Task**. The list shows schedule, next run, last run, status and the start of the last result. **History** shows every run with its full result; **Run Now** starts a run in the background; **Pause**/**Resume** and **✕** change or delete the task.

Command line (works while `ui` or `serve` runs; they pick up changes within a second):

```bash
python3 -m octopussy.cli schedule add news --every 3600 --task "Summarize today's Agentic AI news in five bullet points"
python3 -m octopussy.cli schedule add report --at 16:00 --task "Write a short status report of the wiki"
python3 -m octopussy.cli schedule add morning --daily 08:00 --days mon-fri --task "Plan my day"
python3 -m octopussy.cli schedule list
python3 -m octopussy.cli schedule history morning --full
python3 -m octopussy.cli schedule run morning      # run now, print the result
python3 -m octopussy.cli schedule pause morning    # resume, remove
```

API:

```bash
curl -X POST localhost:8080/api/scheduler -H 'Content-Type: application/json' \
  -d '{"name": "Morning", "action_type": "agent_task", "description": "Plan my day",
       "trigger_type": "daily", "time_of_day": "08:00", "weekdays": [0,1,2,3,4]}'
curl 'localhost:8080/api/scheduler/history?task_id=<id>&limit=20'
```

### Own channel

Subclass `BaseChannelAdapter` (`send`, `receive`) from `octopussy.channels.gateway` and either register it with `register_adapter(name, adapter)` or export it from a plugin (`octopussy_channels`, [section 12](#12-data-folder-persistence-plugins-docker)).

### Speech and web search

- **Speech tools:** output needs `espeak-ng`, `espeak` or `pico2wave`; input needs `faster-whisper`, `whisper` or your own `OCTO_STT_COMMAND` (`OCTO_STT_MODEL` picks the Whisper model). The voice button in the UI uses the browser instead.
- **Web search:** `OCTO_SEARXNG_URL` if set (the instance must allow JSON output), otherwise DuckDuckGo. Errors are reported, no results are made up.

---

## 10. Web UI: login, users, API, appearance

Start: `python3 -m octopussy.cli ui [--host 127.0.0.1] [--port 8080] [--no-services]`. The default host is `127.0.0.1`.

### Login

`security.require_login` is on by default (`OCTOPUSSY_REQUIRE_LOGIN=false` switches it off; then the console is a single-user admin console and should stay on `127.0.0.1`).

- The admin key comes from `OCTOPUSSY_ADMIN_KEY` (at least 16 characters). Without it, the first start generates one and writes it to `<data_dir>/auth/admin_key.txt` (file mode 0600).
- The browser shows a login page; after login an HttpOnly, `SameSite=Strict` cookie signed with `security.secret_key` (`OCTO_SECRET_KEY`; empty = random key in `<data_dir>/auth/secret_key`) is valid for `session_hours`.
- Scripts send the key as `Authorization: Bearer <key>` or `X-API-Key: <key>`.
- Users are stored in `<data_dir>/auth/users.json` (0600) with a SHA-256 digest of the key, never the key itself.

### Users and roles

```bash
python3 -m octopussy.cli users add alice            # prints the new key once
python3 -m octopussy.cli users add bob --role admin
python3 -m octopussy.cli users list
python3 -m octopussy.cli users rotate alice         # new key, the old one stops working
python3 -m octopussy.cli users deactivate alice     # or: activate
```

The same is possible in the web UI for admins (`POST /api/auth/users`).

| Role | May |
|---|---|
| `admin` | everything: users, MCP servers, tool permissions, global LLM settings, scheduler, channels, diagnosis, all sessions |
| `user` | own sessions and tasks, session LLM settings; tools up to `security.user_max_risk`; no admin endpoints (HTTP 403) |

### Token budgets

Every LLM call of the web UI, the CLI (`run`, `agent`, `team`, user `OCTOPUSSY_USER` or `cli:<login>`), the scheduler, the listeners and the webhook is booked on the user's budget. Before a call Octopussy checks that it still fits; afterwards it books the tokens the provider reports (or an estimate of 4 characters per token if it reports none).

- `per_user_token_budget` (`OCTO_USER_TOKEN_BUDGET`), `global_token_budget` (`OCTO_GLOBAL_TOKEN_BUDGET`); `0` = unlimited.
- `budget_period`: `daily`, `monthly` or `total`. Usage is stored in `<data_dir>/security/token_usage.json`.
- An exhausted budget gives HTTP 429 in the web UI and exit code 2 in `run`/`agent`.
- Check: `python3 -m octopussy.cli budget [user]` or `GET /api/budget`.

**One user gets more (or fewer) tokens.** Admins have no larger budget by default; every user starts with `per_user_token_budget`. The local operator changes the limit of one user on the command line:

```bash
python3 -m octopussy.cli budget alice --set 500000   # own limit per period, 0 = unlimited
python3 -m octopussy.cli budget alice --clear        # remove it, the default applies again
python3 -m octopussy.cli budget alice --reset        # usage of the current period back to 0
python3 -m octopussy.cli budget --list               # everybody with usage or an own limit
```

- Use the budget name under which the tokens are booked: the login name in the web UI, `cli:<login>` (or `OCTOPUSSY_USER`) on the command line, `scheduler`, `telegram:<chat id>`, `email:<address>`, `webhook:<sender>`.
- Own limits are kept in `user_limits` of `token_usage.json` and survive a new period. Running processes (web UI, `serve`) read the file again before each check, so no restart is needed.
- The global budget still applies: raise `global_token_budget` as well if it is smaller.
- `GET /api/budget` reports the effective limit of the signed-in user in `per_user_budget` and the configured default in `default_user_budget`.

### API

All `/api/*` paths need a login when `require_login` is on (HTTP 401 otherwise). "Admin" = admin role required.

| Method and path | Purpose |
|---|---|
| `GET /health` | Process is alive (no login, does not check the LLM) |
| `POST /api/login`, `POST /api/logout` | `{"api_key": "..."}` sets / clears the cookie |
| `GET /api/me` | Signed-in user and role |
| `GET /api/budget` | Own usage and remaining tokens (admins: statistics of all users) |
| `GET`, `POST /api/auth/users` | Admin. List; `{"action": "create"\|"rotate"\|"deactivate"\|"activate", "username": "...", "role": "user"}` |
| `GET /api/status` | Real provider check |
| `GET /api/llm/providers` | Supported providers |
| `POST /api/execute` | Run a task: `{"task": "...", "session_id": "..."}` (HTTP 429 when the budget is used up) |
| `GET /api/tools`, `POST /api/tools/permissions` | List tools; admin: `{"disabled": ["shell"]}` (persisted) |
| `GET`, `POST /api/mcp/servers`, `POST /api/mcp/servers/delete` | List; admin: connect (persisted) or remove `{"name": "..."}` |
| `GET /api/adapters` (`?probe=1`), `POST /api/adapters/configure` | Channels (configure: admin) |
| `GET`, `POST /api/sessions`, `GET /api/sessions/history`, `POST /api/sessions/delete` | Own sessions (admins: all) |
| `POST /api/llm/configure` | LLM settings, `scope` = `session` or `global` (global: admin) |
| `GET`, `POST /api/scheduler`, `POST /api/scheduler/run_now` (`"background": true` returns at once), `/toggle`, `/delete` | Scheduled tasks (changes: admin, persisted); fields in [section 9](#scheduler) |
| `GET /api/scheduler/history?task_id=&limit=` | Runs with full results, newest first |

Colors are CSS variables in `:root` of `octopussy/ui/static/styles.css` (for example `--bg`, `--card-bg`, `--accent-cyan`, `--text`). Edit them and reload the page.

---

## 11. Code layout and tests

```
octopussy/
├── agents/       ReACT, tool-call parser (toolcall.py), Plan-and-Execute, Reflection, Judge
├── channels/     Telegram, e-mail, webhook gateway, listeners, inbound webhook
├── efficiency/   Tiered cache, event bus (building blocks, not in the request path)
├── extensions/   Plugin loader
├── doctor/       Diagnostics and repair
├── jev/          Jev client
├── llm/          Real LLM providers and failover
├── mcp/          MCP client and server
├── memory/       Sessions, working and episodic memory, wiki
├── multiagent/   Team patterns
├── multimodal/   Speech and attachments
├── resilience/   Circuit breaker, backoff, rate limiter, saga
├── scheduler/    Scheduled tasks, run history
├── security/     Harness, guardrails, login/users, RBAC, token budget
├── skills/       Agent Skills and self-learning
├── tools/        Registry, built-in and polyglot tools
├── ui/           Web server and static files
├── workflows/    Pipeline, blackboard, coordinator, tree
├── cli.py        Command line (run, agent, team, ui, serve, schedule, users, budget, ...)
└── runtime.py    Assembles tools, plugins, MCP, harness, skills and budget
```

```bash
python3 -m unittest discover -s tests -p "test_*.py"
```

The tests use the doubles in `tests/support/mock_llm.py` and need no model or key. Passing tests do not prove that your providers work; use `doctor` and a real task for that.

---

## 12. Data folder, persistence, plugins, Docker

### Data folder

All runtime data is kept below one folder: `OCTOPUSSY_DATA_DIR`, else `data_dir` of the configuration (relative to the file), else `data` in the current folder.

| Path below the data folder | Content | Overridden by |
|---|---|---|
| `wiki/` | LLM wiki (wiki tools, MCP server, doctor, scheduler) | `memory.wiki_dir`, `OCTOPUSSY_WIKI_DIR` |
| `skills/` | Learned skills and `_pending` proposals | – |
| `agents/` | Agents created with `create_agent` | – |
| `sessions/` | Web UI sessions | `memory.sessions_dir`, `OCTO_SESSIONS_DIR` |
| `auth/` | `users.json`, generated `admin_key.txt` and `secret_key` (0600) | `OCTOPUSSY_ADMIN_KEY`, `OCTO_SECRET_KEY` |
| `security/token_usage.json` | Token budgets | – |
| `state/mcp_servers.json` | MCP servers added in the web UI | – |
| `state/tool_permissions.json` | Tools disabled in the web UI | – |
| `scheduler/tasks.json` | Scheduled tasks | `scheduler.persistence_path` |
| `scheduler/history.jsonl` | Runs of the scheduled tasks with their results | next to `tasks.json` |

Everything in this table survives a restart. Back up the data folder; keep `auth/` private.

### Plugins

Python files in `plugins/` (`plugins_dir`, `OCTOPUSSY_PLUGINS_DIR`) are loaded automatically by `ui`, `serve`, `run`, `agent` and `team`; `plugins_enabled: false` switches this off. A plugin may export:

- `octopussy_tools`: list of `@tool` functions or `BaseTool` objects. They pass the harness like built-in tools.
- `octopussy_providers`: `{"name": BaseLLMProvider subclass}`; select it with `llm.provider: "name"`. The constructor receives `model`, `base_url` and `api_key` if it accepts them.
- `octopussy_channels`: `{"name": BaseChannelAdapter object}`; add the name to `channels.poll_adapters` to have its messages answered.

A plugin that fails to import is skipped and reported in the log and in `octopussy doctor`. Plugins run with the rights of the Octopussy process. Example: `cp examples/plugins/text_stats_plugin.py plugins/`.

### Docker

```bash
export OCTOPUSSY_ADMIN_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
docker compose up -d                                   # console on http://127.0.0.1:8080
docker compose --profile ollama up -d                  # plus an Ollama container
docker compose exec ollama ollama pull qwen2.5:3b
docker compose -f docker-compose.yml -f docker-compose.gpu.yml --profile ollama up -d   # Ollama with NVIDIA GPU
```

- The image contains the program, `skills/`, `examples/`, `plugins/`, `octopussy.json` and `config.yaml`; it runs as a non-root user. `requirements.txt` must install, otherwise the build fails.
- The console listens on `0.0.0.0:8080` inside the container with login required; compose publishes it on `127.0.0.1:8080` only.
- Port 8088 is the inbound webhook (`OCTO_WEBHOOK_ENABLED=true`, `OCTO_WEBHOOK_SECRET=...`).
- `/app/data` is a volume; `./plugins` is mounted read-only.
- To use only the Ollama container as LLM, set `OCTO_LLM_PROVIDER=ollama` and `OCTO_LLM_MODEL=<pulled model>` in the `environment` of the `octopussy` service. An Ollama server on the host is reachable as `http://host.docker.internal:11434`.
