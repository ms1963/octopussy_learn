# 💠 Octopussy Agentic AI Platform — For Dummies

[![CI](https://github.com/ms1963/octopussy_learn/actions/workflows/ci.yml/badge.svg)](https://github.com/ms1963/octopussy_learn/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Welcome to **Octopussy**! This guide explains what the system does and how to set it up, configure it, and run it in simple steps.

---

## Purpose & Scope

I developed Octopussy to have a **basic Agentic AI platform in Python for teaching people about Agentic AI**.

- **A teaching platform, not a feature-complete product:** Octopussy does not contain all Agentic AI features. More comprehensive platforms such as [Mercury Agent](https://github.com/ms1963/Mercury-Agent-featuring-Jev) offer a much broader feature set.
- **A base for more complex platforms:** Octopussy is meant as a foundation for building more complex Agentic AI platforms. Just take the existing code and extend it, without needing to start from scratch.

---

## Article: Eight Arms, One Mission

[**Eight Arms, One Mission: How to build your own agentic AI system**](docs/Eight_Arms_One_Mission.pdf) (PDF; also as [Word](docs/Eight_Arms_One_Mission.docx)) explains how AI agents work and how to build your own, using Octopussy as the example. It accompanies the course "Building Your Own Agentic AI System", Parts 0 to 6, and contains the slide figures. The text reflects the state of January 2027 (Octopussy_learn 2.4.0 / 2.5.0).

---

## 1. What is Octopussy?

Think of **Octopussy** as an operating system for intelligent AI agents:
- **Jev System-1 hints:** Optional routing hint from the Jev decision model (`typesafe/jev-1.16`, OpenRouter Decisions API). Jev only gives a hint with a calibrated confidence; the ReACT agent always does the work.
- **Karpathy LLM Wiki:** An organized markdown knowledge base that stores and interlinks everything the agents learn.
- **Model Context Protocol (MCP), revision 2026-07-28 only:** Connects to external tools and exposes its own tools. Older revisions (with the `initialize` handshake) are refused.
- **Polyglot Tools:** Build tools in Python, Node.js, Bash, C or any other language with a `tool.json` file.
- **Agent Skills (agentskills.io) and Self-Learning:** Agents load skills on demand and propose new skills themselves; a human approves them.
- **Harness with Guardrails:** Every tool call passes guardrails, a tool policy and, for dangerous tools, a human approval.
- **Multi-Agent Teams:** Supervisor, sequential, parallel, review, debate, blackboard and handoff teams, plus the older workflows (Pipelines, Shared Blackboards, Coordinator-Workers, Hierarchical Trees).
- **Scheduler:** Agent tasks every N seconds, once at a given time or daily (optionally on some weekdays), with a task description and a run history in the web UI, the API and the CLI (`octopussy schedule`).
- **Channels:** Telegram, e-mail (SMTP/IMAP) and signed webhooks; background listeners answer allowed senders (`octopussy serve`).
- **Users, roles and token budgets:** API-key login for the web UI, roles `admin` and `user`, per-user and global token budgets per month.
- **Self-Healing Doctor:** Automatically diagnoses problems and repairs missing folders and settings on its own.
- **Modern Web Dashboard:** A dark cybernetic interface to chat with agents, inspect reasoning, run tools and manage scheduled tasks.

---

## 2. Requirements

You only need:
- **Python 3.10, 3.11, or 3.12**
- A standard terminal or command prompt (Windows, macOS, or Linux).

*(No database is required.)* Octopussy needs a **real LLM**: a local one (Ollama, vLLM, LM Studio or any OpenAI-compatible server) or a cloud provider (OpenRouter, OpenAI, Anthropic, Azure OpenAI, AWS Bedrock).

### Real systems only
Octopussy contains no simulator, no mock provider and no canned answers outside the tests:
- Without a reachable LLM, `run`, `agent`, `team` and the web UI stop with a clear error (exit code 2, HTTP 503). There is no silent offline substitute.
- The web UI runs every task through the guarded ReACT agent with the real tool registry, MCP servers, skills and harness.
- MCP servers added in the web UI are started/contacted and their tools imported; if that fails, the server is not added (HTTP 502).
- Channels send for real: Telegram Bot API, SMTP/IMAP e-mail, signed HTTP webhooks. An unconfigured channel refuses to send. Background listeners answer allowed Telegram chats and e-mail senders; a signed inbound webhook answers HTTP callers (`octopussy serve`).
- `web_search` queries SearXNG (`OCTO_SEARXNG_URL`) or DuckDuckGo; speech uses local engines (espeak-ng/espeak/pico2wave, whisper/faster-whisper or `OCTO_STT_COMMAND`). Missing engines or network give an error, never invented output.
- Test doubles (`tests/support/mock_llm.py`) exist only for the unit tests.

---

## 3. Quick Setup

### Step 1: Get the code
```bash
git clone https://github.com/ms1963/octopussy_learn.git
cd octopussy_learn
```
Runtime data goes to `data/` next to the configuration file (or `OCTOPUSSY_DATA_DIR`).

### Step 2: Create a virtual environment and install the optional packages
```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt  # requests and PyYAML; the core also runs without them
```

### Step 3: Connect a real LLM (pick one)
```bash
# Local, free: install Ollama (https://ollama.com/download), then
ollama pull qwen2.5:3b
export OCTO_LLM_PROVIDER=ollama OCTO_LLM_MODEL=qwen2.5:3b

# Or cloud, via OpenRouter
export OPENROUTER_API_KEY="sk-or-..."
export OCTO_LLM_PROVIDER=openrouter OCTO_LLM_MODEL=openai/gpt-5.4-mini
```
Check the connection with `python3 -m octopussy.cli doctor`.

`qwen2.5:3b` is small enough for a CPU. It calls tools, but it is slow there and its answers are often weak. Use a larger model for real work. All other providers are described in [CONFIGURATION_GUIDE.md](CONFIGURATION_GUIDE.md).

---

## 4. How to Run Octopussy

### Option A: Launch the Web Dashboard (Easiest & Prettiest!)
Open your terminal and run:
```bash
python3 -m octopussy.cli ui
```
Now open your web browser and go to:
👉 **`http://localhost:8080`**

From this dashboard, you can:
- Type questions or instructions in the prompt box.
- Click the preset buttons.
- Follow the agent's steps, tool calls and answers.

> **Login:** the web UI asks for an API key. On the first start the admin key is written to `data/auth/admin_key.txt` (or set `OCTOPUSSY_ADMIN_KEY` yourself). Add users with `python3 -m octopussy.cli users add alice`. Users of role `user` get their own sessions, a token budget and only tools up to `security.user_max_risk`. The console listens on `127.0.0.1`; use `--host 0.0.0.0` only behind a TLS reverse proxy.

To use a different port (e.g. 9000):
```bash
python3 -m octopussy.cli ui --port 9000
```

---

### Option B: Run Tasks Directly in the Terminal
Every task goes to the configured LLM, which decides which tools to use:
```bash
python3 -m octopussy.cli run "What is 42 * 10 + 8? Use the calculator."
python3 -m octopussy.cli run "Write a wiki page about agent collaboration patterns"
python3 -m octopussy.cli run "Search the wiki for Architecture"
python3 -m octopussy.cli run -a notes.txt "Summarize the attached file"
```
`run` does not learn skills; `agent` (below) does.

---

### Option C: List All Available Tools
```bash
python3 -m octopussy.cli tools          # local tools (built-in + polyglot)
python3 -m octopussy.cli tools --mcp    # also connect the MCP servers from the config
```

---

### Option C2: Tools, agents, skills, teams, MCP

**Build a tool in another language.** A tool is a folder with a `tool.json` and a program. The program reads its arguments as JSON from stdin and prints the result:
```bash
python3 -m octopussy.cli tools new reverse_text --lang node --dir tools   # also: python, bash, c
```
Examples: `examples/polyglot_tools/` (Python, Node.js, Bash, C).

**Run the ReACT agent.** The agent sends name, description and input schema of every tool to the model (in the MCP `tools/list` format). It asks for `Action: {"tool": ..., "arguments": {...}}`, but also executes tool calls that a model writes as tags (`<tool name="...">`, `<tool_call>`, `<function=...>`, `<invoke name="...">`) and native Ollama `tool_calls`. Arguments are parsed safely, even when they contain brackets, commas or code. The nested-LLM tool `llm_generate` is hidden unless `allowed_tools` names it:
```bash
python3 -m octopussy.cli agent "Turn 'Hello, World (2026)!' into a slug"
python3 -m octopussy.cli agent --allow calculator,file_read "..."   # restrict the run to these tools
```

**Skills (agentskills.io).** Skills live in `skills/<name>/SKILL.md`. Self-learned skills wait in quarantine until approved:
```bash
python3 -m octopussy.cli skills list
python3 -m octopussy.cli skills validate skills/security-review
python3 -m octopussy.cli skills pending
python3 -m octopussy.cli skills approve <name>      # or: reject <name>
```

**Multi-agent teams.** Describe a team in JSON or YAML and run it:
```bash
python3 -m octopussy.cli team examples/teams/review_team.json "Explain prompt injection" --transcript
```

**MCP server (2026-07-28).**
```bash
python3 -m octopussy.mcp --tools-dir examples/polyglot_tools                 # stdio
OCTOPUSSY_ADMIN_KEY=... python3 -m octopussy.mcp --http --port 8765          # Streamable HTTP, bearer key required
```

**Security.** Configuration and CLI cannot switch the harness off. It blocks prompt injection and secret leaks, enforces a tool policy (`harness` in `config.yaml`), asks before dangerous tools run, and marks every tool output and every message between agents as untrusted data. See `SECURITY.md`.

---

### Option D: Run the Self-Diagnosis & Doctor
Check system health and auto-repair any issues:
```bash
python3 -m octopussy.cli doctor
python3 -m octopussy.cli self-diagnose
```

---

### Option E: Schedule Agent Tasks
Scheduled tasks run inside `ui` and `serve`. The task description is the instruction the agent gets:
```bash
python3 -m octopussy.cli schedule add news --every 3600 --task "Summarize today's Agentic AI news"
python3 -m octopussy.cli schedule add report --at 16:00 --task "Write a short status report of the wiki"
python3 -m octopussy.cli schedule add morning --daily 08:00 --days mon-fri --task "Plan my day"
python3 -m octopussy.cli schedule list
python3 -m octopussy.cli schedule run morning            # run now and print the result
python3 -m octopussy.cli schedule history morning --full
python3 -m octopussy.cli schedule pause morning          # also: resume, remove
```
The web UI has the same functions under **⏰ Scheduler** (with a **History** panel). Times use `scheduler.timezone` (empty = the computer's time zone). Details: [CONFIGURATION_GUIDE.md](CONFIGURATION_GUIDE.md#scheduler).

---

### Option F: Users, Budgets and Background Services
```bash
python3 -m octopussy.cli users add alice               # prints the API key once; --role admin for admins
python3 -m octopussy.cli users list
python3 -m octopussy.cli budget alice                  # used and remaining tokens
python3 -m octopussy.cli budget alice --set 500000     # own limit for alice (0 = unlimited); also for admins
python3 -m octopussy.cli budget alice --clear          # back to the default; --reset sets the usage to 0
python3 -m octopussy.cli budget --list                 # all users with usage or an own limit
python3 -m octopussy.cli serve                         # scheduler, Telegram/e-mail listeners, inbound webhook without the UI
```

---

### Option G: Run the Automated Test Suite
The tests use test doubles for the LLM, so they need no model or API key. They check the code, not your providers:
```bash
python3 -m unittest discover -s tests -p "test_*.py"
```

---

## 5. Configuration

Settings come from `octopussy.json` (or `-c <file>`), and environment variables override the file. The most important variables:

| Setting | Environment Variable | Default | Purpose |
|---|---|---|---|
| **LLM provider / model** | `OCTO_LLM_PROVIDER`, `OCTO_LLM_MODEL` | from `octopussy.json` (`openrouter`, `openai/gpt-5.4-mini`) | Primary LLM |
| **LLM key / URL** | `OCTO_LLM_API_KEY`, `OCTO_LLM_BASE_URL` | *(provider default)* | For any provider |
| **OpenRouter key** | `OPENROUTER_API_KEY` | *(empty)* | Used only for OpenRouter and Jev |
| **Ollama URL** | `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama |
| **Fallback** | `OCTO_FALLBACK_PROVIDER`, `OCTO_FALLBACK_MODEL` | from `octopussy.json` (`ollama`, `gemma4:12b`) | Second real provider |
| **Ollama tuning** | `OLLAMA_NUM_CTX`, `OLLAMA_THINK`, `OLLAMA_TIMEOUT` | `16384`, `false`, `180` | Context window, thinking of reasoning models, timeout in seconds |
| **Telegram Bot** | `TELEGRAM_BOT_TOKEN` | *(empty)* | Telegram channel |
| **E-mail** | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `IMAP_HOST` | *(empty)* | SMTP/IMAP channel |
| **Webhook** | `OCTO_WEBHOOK_URL`, `OCTO_WEBHOOK_SECRET` | *(empty)* | Outbound POST, HMAC-SHA256 signed |
| **Inbound webhook** | `OCTO_WEBHOOK_ENABLED`, `OCTO_WEBHOOK_HOST`, `OCTO_WEBHOOK_PORT` | off, `127.0.0.1`, `8088` | Signed HTTP requests answered by the agent |
| **Listeners** | `OCTO_TELEGRAM_ENABLED`, `OCTO_TELEGRAM_ALLOWED`, `OCTO_EMAIL_ENABLED`, `OCTO_EMAIL_ALLOWED` | off, nobody | Answer incoming Telegram messages / e-mails |
| **Login** | `OCTOPUSSY_ADMIN_KEY`, `OCTOPUSSY_REQUIRE_LOGIN`, `OCTO_SECRET_KEY` | generated, `true`, generated | Web UI access |
| **Token budgets** | `OCTO_USER_TOKEN_BUDGET`, `OCTO_GLOBAL_TOKEN_BUDGET` | from the configuration | Per user / all users per period |
| **Data folder** | `OCTOPUSSY_DATA_DIR` | `data` | Wiki, skills, agents, sessions, users, budgets, scheduler, UI state |
| **Plugins** | `OCTOPUSSY_PLUGINS_DIR` | `plugins` | Python plugins loaded at start |
| **Jev** | `OCTO_JEV_API_KEY` (or `OPENROUTER_API_KEY`), `OCTO_JEV_ENABLED` | enabled | Optional routing hint |
| **Web search** | `OCTO_SEARXNG_URL` | DuckDuckGo | Your own SearXNG instance |
| **Sessions** | `OCTO_SESSIONS_DIR` | `data/sessions` | Web UI sessions (without API keys) |

The UI port is set with `ui --port`. The full reference is in [CONFIGURATION_GUIDE.md](CONFIGURATION_GUIDE.md), Docker is covered in [SETUP_GUIDE.md](SETUP_GUIDE.md).

---

## 6. Project Layout

```text
octopussy/
├── octopussy/             # Core platform code
│   ├── agents/            # ReACT (+ tool-call parser), Plan-and-Execute, Reflection, Judge
│   ├── channels/          # E-mail, Telegram, webhook gateway, listeners, inbound webhook
│   ├── config.py          # Configuration loader
│   ├── config/            # Package that re-exports config.py
│   ├── doctor/            # Self-diagnosis and repair engine
│   ├── efficiency/        # Tiered cache, Event bus (building blocks, not in the request path)
│   ├── extensions/        # Plugin loader (tools, providers, channels)
│   ├── help/              # Built-in manual
│   ├── i18n/              # Multi-language translations
│   ├── jev/               # Michael Stal's Jev System-1 Reflex Engine
│   ├── llm/               # LLM providers (Ollama, OpenRouter, Failover)
│   ├── mcp/               # MCP client & server, revision 2026-07-28 only
│   ├── memory/            # Working memory, Episodic memory, Karpathy Wiki
│   ├── multiagent/        # Supervisor, sequential, parallel, review, debate, blackboard, handoff
│   ├── multimodal/        # Speech and file attachments
│   ├── resilience/        # Circuit Breakers, Sagas, Backoff, Rate limiters
│   ├── scheduler/         # Scheduled tasks: every N s, once at a time, daily; run history
│   ├── security/          # Agent harness, guardrails, login/users, RBAC, token budgets
│   ├── skills/            # Agent Skills (agentskills.io) and self-learning
│   ├── tools/             # Built-in tools, registry, polyglot tools
│   ├── ui/                # Cybernetic Web Dashboard (HTML/CSS/JS)
│   └── workflows/         # Pipeline, Blackboard, Coordinator, Tree
├── skills/                # Bundled Agent Skills (SKILL.md)
├── examples/              # LLM configs, polyglot tools, team files
├── tests/                 # Comprehensive unit & integration tests
├── README.md              # This guide for dummies
└── requirements.txt       # Python dependencies
```

Enjoy building with **Octopussy**! 🚀
