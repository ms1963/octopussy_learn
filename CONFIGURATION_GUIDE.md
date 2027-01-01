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
9. [Channels, scheduler, speech, web search](#9-channels-scheduler-speech-web-search)
10. [Web UI API and appearance](#10-web-ui-api-and-appearance)
11. [Code layout and tests](#11-code-layout-and-tests)
12. [Known limitations](#12-known-limitations)

---

## 1. Where settings come from

From highest to lowest priority:

1. Web UI session settings (`Cmd+L` / `Ctrl+L`) — LLM only.
2. Environment variables.
3. The configuration file: `-c <file>`, else `OCTOPUSSY_CONFIG`, else `octopussy.json` in the current folder. JSON or YAML.
4. Built-in defaults.

A `.env` file is not loaded by Python itself. `docker compose` reads it only to fill `${...}` in the compose files.

`config.yaml` in the repository is **not loaded** unless you pass it explicitly, and many of its sections are not used by the code (see [Known limitations](#12-known-limitations)).

---

## 2. `octopussy.json`

These are the keys the loader reads:

```json
{
  "llm": {
    "provider": "openrouter",
    "model": "openai/gpt-4o-mini",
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
  "skills_dirs": ["skills", "data/skills"]
}
```

Do not put API keys into the file; use environment variables.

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

- `max_risk` (`safe`, `moderate`, `dangerous`; default `moderate`): tools up to this level run directly, higher ones need approval. The CLI asks on the console; `agent --allow <tools>` restricts the run to an allow list. The web UI and the scheduler have no approver, so such calls are refused there.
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

## 9. Channels, scheduler, speech, web search

A channel is active only when its required variable is set. An unconfigured channel refuses to send.

| Channel | Required | Optional |
|---|---|---|
| Telegram | `TELEGRAM_BOT_TOKEN` | – |
| E-mail | `SMTP_HOST` | `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `IMAP_HOST` |
| Webhook (outbound) | `OCTO_WEBHOOK_URL` | `OCTO_WEBHOOK_SECRET`: header `X-Octopussy-Signature: sha256=<HMAC of the body>` |

- **Own channel:** subclass `BaseChannelAdapter` (`send`, `receive`) from `octopussy.channels.gateway` and register it with `register_adapter(name, adapter)`.
- **Scheduler:** runs inside the web UI process. Agent tasks use the real LLM without an approver. Unknown actions are marked as failed. Tasks are kept in memory and are lost on restart.
- **Speech tools:** output needs `espeak-ng`, `espeak` or `pico2wave`; input needs `faster-whisper`, `whisper` or your own `OCTO_STT_COMMAND` (`OCTO_STT_MODEL` picks the Whisper model). The voice button in the UI uses the browser instead.
- **Web search:** `OCTO_SEARXNG_URL` if set (the instance must allow JSON output), otherwise DuckDuckGo. Errors are reported, no results are made up.

---

## 10. Web UI API and appearance

Start: `python3 -m octopussy.cli ui [--host 127.0.0.1] [--port 8080]`. There is **no authentication**.

| Method and path | Purpose |
|---|---|
| `GET /health` | Process is alive (does not check the LLM) |
| `GET /api/status` | Real provider check |
| `GET /api/llm/providers` | Supported providers |
| `POST /api/execute` | Run a task: `{"task": "...", "session_id": "default"}` |
| `GET /api/tools`, `POST /api/tools/permissions` | List tools; `{"disabled": ["shell"]}` |
| `GET`, `POST /api/mcp/servers` | List or connect MCP servers |
| `GET /api/adapters` (`?probe=1`), `POST /api/adapters/configure` | Channels |
| `GET`, `POST /api/sessions`, `GET /api/sessions/history`, `POST /api/sessions/delete` | Sessions |
| `POST /api/llm/configure` | LLM settings, `scope` = `session` or `global` |
| `GET`, `POST /api/scheduler`, `POST /api/scheduler/run_now`, `/delete` | Scheduled tasks |

Colors are CSS variables in `:root` of `octopussy/ui/static/styles.css` (for example `--bg`, `--card-bg`, `--accent-cyan`, `--text`). Edit them and reload the page.

---

## 11. Code layout and tests

```
octopussy/
├── agents/       ReACT, Plan-and-Execute, Reflection, Judge
├── channels/     Telegram, e-mail, webhook gateway
├── doctor/       Diagnostics and repair
├── jev/          Jev client
├── llm/          Real LLM providers and failover
├── mcp/          MCP client and server
├── memory/       Sessions, working and episodic memory, wiki
├── multiagent/   Team patterns
├── multimodal/   Speech and attachments
├── resilience/   Circuit breaker, backoff, rate limiter, saga
├── scheduler/    Scheduled tasks
├── security/     Harness, guardrails, RBAC, token budget
├── skills/       Agent Skills and self-learning
├── tools/        Registry, built-in and polyglot tools
├── ui/           Web server and static files
├── workflows/    Pipeline, blackboard, coordinator, tree
└── runtime.py    Assembles tools, MCP, harness and skills
```

```bash
python3 -m unittest discover -s tests -p "test_*.py"
```

The tests use the doubles in `tests/support/mock_llm.py` and need no model or key. Passing tests do not prove that your providers work; use `doctor` and a real task for that.

---

## 12. Known limitations

- The web UI has no login.
- Data paths (`data/wiki`, `data/skills`, `data/agents`) are relative to the current folder. `OCTOPUSSY_DATA_DIR` only affects the doctor checks; the `wiki_dir` setting is not applied to the wiki tools.
- The `system`, `memory` and `security` blocks of `octopussy.json`, and the `resilience`, `workflows`, `channels`, `scheduler` and `security` sections of `config.yaml`, do not configure the agent runtime.
- RBAC and token budgets exist as modules but are not applied to web UI or CLI agent runs. Set spending limits at your provider.
- Plugins in `plugins/` are not loaded automatically.
- There is no inbound HTTP endpoint for webhooks and no background loop that answers incoming Telegram or e-mail messages.
- MCP servers added in the UI, tool permissions and scheduled tasks are lost on restart.
