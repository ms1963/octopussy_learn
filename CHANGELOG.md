# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.5.1] - 2027-01-02

### Documentation
- New article `docs/Eight_Arms_One_Mission.pdf` and `.docx` ("Eight Arms, One Mission: How to build your own agentic AI system"), linked from the README. No code changes apart from the version number.

## [2.5.0] - 2027-01-02

### Added
- Admin command for token budgets: `octopussy budget <user> --set <tokens>` (own limit per period, `0` = unlimited), `--clear` (default applies again), `--reset` (usage of the current period to 0) and `octopussy budget --list` (all users with usage or an own limit). The output names the effective limit, marks own limits and warns when the global budget is smaller.
- `GET /api/budget`: `per_user_budget` is now the effective limit of the signed-in user; the configured default is in `default_user_budget`. Admin stats include `user_limits`.

### Fixed
- Processes that share `<data_dir>/security/token_usage.json` (web UI, `octopussy serve`, CLI runs) read the file again when another process changed it. Before, a running server kept its own copy in memory and overwrote limits or resets written by another process, and each process booked usage on its own copy.

### Documentation
- README, CONFIGURATION_GUIDE (token budgets: one user gets more tokens, budget names), SETUP_GUIDE and the `security` help topic describe the new options.

## [2.4.0] - 2027-01-01

Documentation release: all documents describe the state of 2.3.0 and later.

### Changed
- README: feature list names the scheduler, the channels with listeners, and login/roles/token budgets; new sections for scheduled tasks (`octopussy schedule`) and for users, budgets and `octopussy serve`; the tool-call formats (`Action:`, tags, native Ollama `tool_calls`) and the hidden `llm_generate` are explained; Ollama variables `OLLAMA_NUM_CTX`, `OLLAMA_THINK`, `OLLAMA_TIMEOUT` in the table; the fallback model default is written as in `octopussy.json` (`gemma4:12b`); the heading "What is new in 2.0" is replaced; project layout names the tool-call parser, listeners, plugin loader and login.
- CONFIGURATION_GUIDE: code layout lists `toolcall.py`, `efficiency/` (not in the request path), `extensions/`, `cli.py` and the scheduler history.
- SETUP_GUIDE: troubleshooting row for a scheduled task that did not run; tag tool calls are executed since 2.3.0.
- SECURITY: tool-call parsing covers tags and native `tool_calls`; note that the scheduler history stores full results; no version in the harness heading.
- Built-in manual (`octopussy help`): new topics `toolcalls`, `scheduler`, `channels`, `security`; the overview lists the scheduler, channels, login and budgets and the available topics; the Jev topic describes Jev as a routing hint (it claimed that Jev makes decisions without the LLM).

## [2.3.0] - 2027-01-01

### Fixed
- Tool calls that a model writes as tags are executed instead of being returned as the answer: `<tool name="x">{...}</tool>`, `<tool-name="x">("k": "v")</tool>`, `<tool_call>{...}</tool_call>`, `<function=x>{...}</function>`, `<invoke name="x"><parameter ...>`, also with typographic quotes. Native Ollama `tool_calls` are read as well. Reported with Ollama and muse-glimmer.
- Story and other writing requests: the agent no longer sees `llm_generate` (a nested, slow second LLM call) unless `allowed_tools` names it; the prompt tells the model to write text itself. A call to the hidden tool gets a hint to answer directly.
- Ollama: `"think": false` is sent by default, so reasoning models answer without a long thinking phase (`OLLAMA_THINK=true|default` changes it); `<think>` blocks are removed from answers.
- Scheduler: a long-running task no longer blocks the other tasks (each run has its own thread).

### Added
- Scheduler: **task description** field in the web UI, API (`description`) and CLI (`--task`); for `agent_task` it is the agent's instruction (required).
- Scheduler: one-time tasks at a time (`at: "16:00"` or `"2027-01-05 16:00"`, UI date-time field) and daily tasks (`trigger_type: "daily"`, `time_of_day: "08:00"`, optional `weekdays`); `scheduler.timezone`.
- Scheduler: run history with the full result of each run in `data/scheduler/history.jsonl`; UI "History" panel with next run, last run and last result per task; `GET /api/scheduler/history`; `POST /api/scheduler/toggle`; `run_now` with `"background": true`.
- CLI `octopussy schedule list|add|remove|pause|resume|run|history`. A running UI or `serve` picks up tasks added by the CLI.

## [2.2.1] - 2027-01-01

Documentation release; no code changes.

### Documentation
- `SETUP_GUIDE.md`: step-by-step setup with a configuration file for two setups, Ollama with `muse-glimmer-1.5` and OpenRouter with `openai/gpt-6-luna-pro` and Jev; Windows PowerShell commands, token limits and new troubleshooting rows.

## [2.2.0] - 2027-01-01

All shipped sample configurations work again; retired model ids are gone from code and samples.

### Fixed
- Sample configurations (`octopussy*.json`, `config.yaml`, `examples/llm_configs/`): retired or deprecated model ids replaced, keys without effect removed, API keys only as `${VAR}` references.
- `llm.temperature` and `llm.max_tokens` of the configuration are now applied.
- OpenAI-compatible providers retry with `max_completion_tokens` (or without a rejected parameter) after HTTP 400.
- Ollama: prompts are no longer cut to Ollama's small default context (`num_ctx` 16384, override with `OLLAMA_NUM_CTX`); `max_tokens` is sent as `num_predict`.
- stdio MCP servers start in the folder of the config file (new key `cwd`) and `python`/`python3` use the running interpreter.

### Added
- Unknown or ineffective configuration keys and literal secrets are reported as warnings.

### Changed
- Current model ids everywhere: code defaults, `configure-llm` provider menus and web UI provider presets (OpenRouter `openai/gpt-5.4-mini`, OpenAI `gpt-6-luna`, Anthropic `claude-sonnet-5-6`, Groq `openai/gpt-oss-120b`, Gemini `gemini-3.8-flash`, Azure: your deployment name, Bedrock `openai.gpt-oss-120b-1:0`). OpenAI's `gpt-4o`/`gpt-4o-mini` are shut down on 2027-01-14.
- A configuration without `llm.model` uses the default model of its provider instead of `gpt-4o-mini` for every provider.
- Test of a forged login cookie no longer fails by chance (fixed suffix "abc" could match the real signature).
- Sample configurations allow 100000 tokens per user (was 25000, used up after a few runs).
- Renamed samples: `octopussy_openrouter_gpt4o_mini_{jev,nojev}.json` → `octopussy_openrouter_{jev,nojev}.json`, `6_openai_gpt4o_to_groq.json` → `6_openai_to_groq.json`.

## [2.1.0] - 2027-01-01

This release removes every item of the former "Known limitations" list and contains all changes of PR #2 (real systems only).

### Added — former limitations removed
- **Web UI login:** API-key login (`security.require_login`, default on) with signed HttpOnly/`SameSite=Strict` cookie, `Authorization: Bearer` / `X-API-Key` for scripts, login page, logout. Admin key from `OCTOPUSSY_ADMIN_KEY` or generated in `<data_dir>/auth/admin_key.txt`; users stored with key digests only. Roles `admin`/`user`; users see only their own sessions. New CLI `octopussy users list|add|rotate|deactivate|activate`; API `/api/login`, `/api/logout`, `/api/me`, `/api/auth/users`, `/api/budget`. `ui --host` now defaults to `127.0.0.1`.
- **RBAC and token budgets applied:** every LLM call of web UI, CLI (`run`, `agent`, `team`), scheduler, listeners and webhook is checked and booked (`security.per_user_token_budget`, `global_token_budget`, `budget_period`; persisted in `<data_dir>/security/token_usage.json`; HTTP 429 / exit code 2 when used up; `octopussy budget`). Role `user` runs tools only up to `security.user_max_risk` without approver. `security.allowed_domains` restricts `http_request`, `web_fetch` and `web_search`.
- **All configuration sections applied:** `system`, `memory`, `security`, `resilience` (circuit breaker, backoff with `retry_on`, rate limiter around every LLM call), `workflows` (`default_engine` react/plan_execute, iteration/plan limits, team defaults and `max_agents`), `channels`, `scheduler` in JSON and YAML; `${VAR}` / `${VAR:default}` expansion; relative paths resolved against the configuration file; invalid values stop the start.
- **One data folder:** `data_dir` / `OCTOPUSSY_DATA_DIR` now applies to wiki tools, learned skills, agents, sessions, users, budgets, scheduler and UI state; `memory.wiki_dir` / `OCTOPUSSY_WIKI_DIR` move the wiki.
- **Plugins loaded automatically** from `plugins_dir` (`octopussy_tools`, `octopussy_providers` selectable as `llm.provider`, `octopussy_channels`); broken plugins are skipped and reported by `doctor`. Example in `examples/plugins/`.
- **Inbound webhook** (`channels.webhook`, default `127.0.0.1:8088`): HMAC-SHA256-signed requests are answered by the agent; optional signed forwarding to `outbound_url`.
- **Channel listeners:** background loops answer Telegram messages and IMAP e-mails from allowed senders (`allowed_chat_ids`, `allowed_senders`; empty = nobody) and polled plugin channels. New command `octopussy serve` runs scheduler, listeners and webhook without the console; `ui` starts them too (`--no-services` to skip).
- **Persistence:** MCP servers added in the UI (`<data_dir>/state/mcp_servers.json`, removable via `/api/mcp/servers/delete`), tool permissions (`state/tool_permissions.json`) and scheduled tasks (`scheduler/tasks.json`) survive restarts.
- **Docker:** image contains `skills/`, `examples/`, `plugins/`, `octopussy.json`, `config.yaml`; runs as non-root; a failing `pip install` fails the build; console started with `--host 0.0.0.0` and login; unused port 8000 removed, webhook port 8088 added; compose publishes on `127.0.0.1` only and has an optional `ollama` service (profile `ollama`); `docker-compose.gpu.yml` now gives the GPU to Ollama.
- `doctor` reports plugins and the login setting.
- `tests/test_v21_no_limitations.py`: 27 tests with real HTTP servers for login, roles, budgets, webhook, listeners, plugins, persistence and configuration; tests now use isolated data folders.

### Documentation
- `CONFIGURATION_GUIDE.md`: "Known limitations" replaced by sections on login/users/budgets, listeners and inbound webhook, data folder, persistence, plugins and Docker; full key reference. `README.md`, `SETUP_GUIDE.md`, `SECURITY.md` updated.

### Changes of PR #2 (real systems only)

- **No simulator:** `octopussy/llm/local_sim.py` and the offline fallback provider are removed; `octopussy/llm/mock.py` moved to `tests/support/mock_llm.py` (tests only). Without a reachable LLM, `run`/`agent`/`team` exit with code 2 and the web UI answers HTTP 503 with a clear error (`LLMNotConfiguredError`).
- **Provider status** (`check_provider_status`) probes the real endpoints and reports `ACTIVE`, `FALLBACK ACTIVE`, `OFFLINE` or `NOT CONFIGURED`. `OPENROUTER_API_KEY` is only used for provider `openrouter`; no implicit `OPENAI_API_KEY`. Azure adds `api-version`; AWS Bedrock uses the OpenAI-compatible endpoint; Anthropic streams real SSE.
- **Web UI `/api/execute`** runs the guarded ReACT agent with the shared runtime (built-in, polyglot and MCP tools, skills, harness); disabled tools are denied by the tool policy. Keyword shortcuts and canned answers are gone.
- **MCP in the web UI:** `POST /api/mcp/servers` really connects the server (`server/discover`, `tools/list`) and imports its tools as `<name>__<tool>`; failures return HTTP 502 and the server is not added.
- **Channels:** real Telegram Bot API, SMTP/IMAP e-mail and HMAC-signed webhooks (`OCTO_WEBHOOK_URL`, `OCTO_WEBHOOK_SECRET`); unconfigured channels refuse to send (`ChannelError`/`ValueError`) instead of reporting success.
- **Jev** is the Jev decision model `typesafe/jev-1.16` over the OpenRouter Decisions API; used only as a routing hint, fails closed on refusal or error.
- **Tools and agents:** `web_search` uses SearXNG or DuckDuckGo and raises on errors; speech uses local engines (espeak-ng/espeak/pico2wave, whisper/faster-whisper, `OCTO_STT_COMMAND`) or raises `SpeechUnavailableError`; `LLMAsAJudge` fails closed; reflection returns nothing for unusable answers; `PlanAndExecuteAgent` executes steps with the guarded ReACT agent; the scheduler marks unknown actions as failed; `wiki_index` really rebuilds `INDEX.md`; the blackboard workflow no longer invents a final solution.
- **Sessions** of the web UI are persisted in `OCTO_SESSIONS_DIR` (default `data/sessions`), without API keys.

- Documentation: `README.md`, `SETUP_GUIDE.md` and `CONFIGURATION_GUIDE.md` rewritten against the code: removed commands, settings and examples that did not exist or returned made-up data (Google Calendar sample, Ollama container steps, `diagnose` command); added known limitations and the missing authentication of the web UI. `SECURITY.md` and `CONTRIBUTING.md` updated.

- `tests/test_real_only.py`: guards for the rules above (webhook with signature, MCP connect over stdio, fail-closed judge, session persistence, no simulator modules).

## [2.0.0] - 2027-01-01

### Changed
- **MCP 2026-07-28 only:** client and server rewritten for the stateless revision (`server/discover`, `_meta`, `MCP-Protocol-Version`/`Mcp-Method` headers, `input_required`, pagination). `initialize`/`ping` and other revisions get refused; config value `http_sse` maps to `http`. Interop tested in both directions with the official Python SDK `mcp` 2.4.1 (stdio and HTTP).
- **ReACT agent:** sends name, description and inputSchema of every tool (MCP `tools/list` format); bracket-safe tool-call parser (`octopussy/agents/toolcall.py`, no `eval`).

### Added
- Polyglot tools (`tool.json`, any language; examples in Python, Node.js, Bash, C; `octopussy tools new`).
- Agent Skills per agentskills.io (`octopussy/skills/agentskills.py`, bundled skills in `skills/`), self-learning with quarantine and approval (`octopussy skills ...`).
- Agent harness with guardrails, tool policy, approvals, secret-exfiltration check and untrusted-output wrapping (`octopussy/security/harness.py`).
- Multi-agent teams: supervisor, sequential, parallel, review, debate, blackboard, handoff (`octopussy/multiagent/`, `octopussy team`, `examples/teams/`).
- CLI commands `agent`, `team`, `skills`, `tools new`, `tools --mcp`; `python -m octopussy.mcp`.
- 53 new tests (`tests/test_v2_features.py`).
- GitHub Actions CI workflow: unit tests on Python 3.10–3.12, stdlib-only job (smoke test + full test suite without `requests`/`pyyaml`), Docker image build.

### Fixed
- `octopussy help <topic>` ignored the topic and always printed the overview.
- Two LLM provider tests (`test_llm_providers_coverage`, `test_llm_providers_comprehensive`) failed when `requests` was not installed; they now patch the HTTP client actually used by each provider module, so they pass with or without `requests`.

## [1.0.0] - 2026-12-06

First public release of the Octopussy Agentic AI Platform on GitHub
(the Python package reports internal version `1.1.0` in `octopussy/__init__.py`).

### Added

- **Dual-process routing:** Jev System-1 reflex engine for sub-millisecond intent routing plus
  System-2 LLM deliberation.
- **Agents:** ReAct, Plan-and-Execute, Reflection and Judge agents.
- **Multi-agent workflows:** Pipeline, Blackboard, Coordinator-Workers and hierarchical Tree patterns.
- **LLM layer:** Ollama, OpenRouter and a universal OpenAI-/Anthropic-compatible adapter, primary/fallback
  failover, local simulation fallback, multimodal attachments, and the interactive `configure-llm` wizard
  with 13 example provider configurations in `examples/llm_configs/`.
- **Memory:** working memory, episodic memory, persistent sessions and the Karpathy-style Markdown wiki.
- **Model Context Protocol (MCP):** client and server implementation.
- **Tools & skills:** built-in tool registry and AgentSkills specification/registry, extension manager.
- **Resilience:** circuit breakers, exponential backoff, rate limiters and sagas.
- **Security:** RBAC, prompt guardrails and token budgets.
- **Channels & scheduling:** Telegram and e-mail adapters, channel gateway, scheduler with recurring patterns.
- **Self-healing doctor:** `doctor` and `self-diagnose` CLI commands.
- **Web dashboard:** cybernetic web UI (`python3 -m octopussy.cli ui`, default port 8080).
- **Deployment:** Dockerfile, `docker-compose.yml` and GPU-enabled `docker-compose.gpu.yml`.
- **Documentation:** `README.md`, `SETUP_GUIDE.md` and `CONFIGURATION_GUIDE.md`.
- **Tests:** 92 unit and integration tests (`python3 -m unittest discover -s tests -p "test_*.py"`).
- Repository files: MIT `LICENSE`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`,
  `.gitignore`, `.editorconfig`, issue and pull request templates.

[Unreleased]: https://github.com/ms1963/octopussy_learn/compare/v2.5.1...HEAD
[2.5.1]: https://github.com/ms1963/octopussy_learn/compare/v2.5.0...v2.5.1
[2.5.0]: https://github.com/ms1963/octopussy_learn/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/ms1963/octopussy_learn/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/ms1963/octopussy_learn/compare/v2.2.1...v2.3.0
[2.2.1]: https://github.com/ms1963/octopussy_learn/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/ms1963/octopussy_learn/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/ms1963/octopussy_learn/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/ms1963/octopussy_learn/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/ms1963/octopussy_learn/releases/tag/v1.0.0
