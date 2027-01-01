# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed — real systems only
- **No simulator:** `octopussy/llm/local_sim.py` and the offline fallback provider are removed; `octopussy/llm/mock.py` moved to `tests/support/mock_llm.py` (tests only). Without a reachable LLM, `run`/`agent`/`team` exit with code 2 and the web UI answers HTTP 503 with a clear error (`LLMNotConfiguredError`).
- **Provider status** (`check_provider_status`) probes the real endpoints and reports `ACTIVE`, `FALLBACK ACTIVE`, `OFFLINE` or `NOT CONFIGURED`. `OPENROUTER_API_KEY` is only used for provider `openrouter`; no implicit `OPENAI_API_KEY`. Azure adds `api-version`; AWS Bedrock uses the OpenAI-compatible endpoint; Anthropic streams real SSE.
- **Web UI `/api/execute`** runs the guarded ReACT agent with the shared runtime (built-in, polyglot and MCP tools, skills, harness); disabled tools are denied by the tool policy. Keyword shortcuts and canned answers are gone.
- **MCP in the web UI:** `POST /api/mcp/servers` really connects the server (`server/discover`, `tools/list`) and imports its tools as `<name>__<tool>`; failures return HTTP 502 and the server is not added.
- **Channels:** real Telegram Bot API, SMTP/IMAP e-mail and HMAC-signed webhooks (`OCTO_WEBHOOK_URL`, `OCTO_WEBHOOK_SECRET`); unconfigured channels refuse to send (`ChannelError`/`ValueError`) instead of reporting success.
- **Jev** is the Jev decision model `typesafe/jev-1.16` over the OpenRouter Decisions API; used only as a routing hint, fails closed on refusal or error.
- **Tools and agents:** `web_search` uses SearXNG or DuckDuckGo and raises on errors; speech uses local engines (espeak-ng/espeak/pico2wave, whisper/faster-whisper, `OCTO_STT_COMMAND`) or raises `SpeechUnavailableError`; `LLMAsAJudge` fails closed; reflection returns nothing for unusable answers; `PlanAndExecuteAgent` executes steps with the guarded ReACT agent; the scheduler marks unknown actions as failed; `wiki_index` really rebuilds `INDEX.md`; the blackboard workflow no longer invents a final solution.
- **Sessions** of the web UI are persisted in `OCTO_SESSIONS_DIR` (default `data/sessions`), without API keys.

### Documentation
- `README.md`, `SETUP_GUIDE.md` and `CONFIGURATION_GUIDE.md` rewritten against the code: removed commands, settings and examples that did not exist or returned made-up data (Google Calendar sample, Ollama container steps, `diagnose` command); added known limitations and the missing authentication of the web UI. `SECURITY.md` and `CONTRIBUTING.md` updated.

### Added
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

[Unreleased]: https://github.com/ms1963/octopussy_learn/compare/v2.0.0...HEAD
[2.0.0]: https://github.com/ms1963/octopussy_learn/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/ms1963/octopussy_learn/releases/tag/v1.0.0
