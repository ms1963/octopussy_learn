# 💠 Octopussy Agentic AI Platform — For Dummies

[![CI](https://github.com/ms1963/octopussy_learn/actions/workflows/ci.yml/badge.svg)](https://github.com/ms1963/octopussy_learn/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Welcome to **Octopussy**! This guide explains what the system does and how to set it up, configure it, and run it in simple steps.

---

## Purpose & Scope

I developed Octopussy to have a **basic Agentic AI platform in Python for teaching people about Agentic AI**.

- **A teaching platform, not a feature-complete product:** Octopussy does not contain all Agentic AI features. More comprehensive platforms such as [Mercury Agent](https://github.com/ms1963/mercury_agent) offer a much broader feature set.
- **A base for more complex platforms:** Octopussy is meant as a foundation for building more complex Agentic AI platforms. Just take the existing code and extend it, without needing to start from scratch.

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
- **Self-Healing Doctor:** Automatically diagnoses problems and repairs missing folders and settings on its own.
- **Modern Web Dashboard:** A dark cybernetic interface to chat with agents, inspect reasoning, and run tools.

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
- Channels send for real: Telegram Bot API, SMTP/IMAP e-mail, signed HTTP webhooks. An unconfigured channel refuses to send.
- `web_search` queries SearXNG (`OCTO_SEARXNG_URL`) or DuckDuckGo; speech uses local engines (espeak-ng/espeak/pico2wave, whisper/faster-whisper or `OCTO_STT_COMMAND`). Missing engines or network give an error, never invented output.
- Test doubles (`tests/support/mock_llm.py`) exist only for the unit tests.

---

## 3. Quick Setup (3 Steps)

### Step 1: Unzip the Archive
Unpack `octopussy.zip` into any folder on your computer:
```bash
unzip octopussy.zip
cd octopussy
```

### Step 2: (Optional) Create a Virtual Environment
```bash
python3 -m venv venv
# On Linux / macOS:
source venv/bin/activate
# On Windows:
venv\Scripts\activate
```

### Step 3: Install Dependencies
```bash
pip install -r requirements.txt
```
*(If you do not have PyYAML installed, `pip install pyyaml` is all you need for core features.)*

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
- Type natural questions or instructions in the prompt box.
- Click the quick-preset buttons (Calculations, Wiki Synthesis, Self-Diagnostics).
- View live thinking streams, reflex actions, and responses.

To use a different port (e.g. 9000):
```bash
python3 -m octopussy.cli ui --port 9000
```

---

### Option B: Run Tasks Directly in the Terminal
Run one-off tasks straight from your command line:
```bash
# Calculate math
python3 -m octopussy.cli run calc 42 * 10 + 8

# Write a knowledge page to the Karpathy Wiki
python3 -m octopussy.cli run "wiki write Architecture Patterns for autonomous agent collaboration"

# Search the knowledge base
python3 -m octopussy.cli run "wiki search Architecture"
```

---

### Option C: List All Available Tools
```bash
python3 -m octopussy.cli tools          # local tools (built-in + polyglot)
python3 -m octopussy.cli tools --mcp    # also connect the MCP servers from the config
```

---

### Option C2: What is new in 2.0

**Build a tool in another language.** A tool is a folder with a `tool.json` and a program. The program reads its arguments as JSON from stdin and prints the result:
```bash
python3 -m octopussy.cli tools new reverse_text --lang node --dir tools   # also: python, bash, c
```
Examples: `examples/polyglot_tools/` (Python, Node.js, Bash, C).

**Run the ReACT agent.** The agent sends name, description and input schema of every tool to the model (in the MCP `tools/list` format). Tool calls are parsed safely, even when arguments contain brackets, commas or code:
```bash
python3 -m octopussy.cli agent "Turn 'Hello, World (2026)!' into a slug"
python3 -m octopussy.cli agent --allow shell "..."   # pre-approve one dangerous tool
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

### Option E: Run the Automated Test Suite
To verify that everything works 100%:
```bash
python3 -m unittest discover -s tests -p "test_*.py"
```

---

## 5. Configuration (Optional)

Octopussy reads these environment variables (an LLM is required; channels are optional):

| Setting | Environment Variable | Default | Purpose |
|---|---|---|---|
| **Data Directory** | `OCTOPUSSY_DATA_DIR` | `./data` | Where Wiki and Memory files are saved |
| **OpenRouter Key** | `OPENROUTER_API_KEY` | *(empty)* | For OpenRouter cloud LLM models |
| **Ollama URL** | `OLLAMA_BASE_URL` | `http://localhost:11434` | For local Ollama models |
| **LLM provider / model** | `OCTO_LLM_PROVIDER`, `OCTO_LLM_MODEL`, `OCTO_LLM_API_KEY` | `openrouter`, `gpt-4o-mini` | Primary LLM (`OPENROUTER_API_KEY` is used only for provider `openrouter`) |
| **Telegram Bot** | `TELEGRAM_BOT_TOKEN` | *(empty)* | For Telegram chat integration |
| **E-mail** | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `IMAP_HOST` | *(empty)* | Real SMTP/IMAP channel |
| **Webhook** | `OCTO_WEBHOOK_URL`, `OCTO_WEBHOOK_SECRET` | *(empty)* | HTTP POST channel, HMAC-SHA256 signed with the secret |
| **Jev** | `OCTO_JEV_API_KEY` (or `OPENROUTER_API_KEY`), `OCTO_JEV_MODEL` | `typesafe/jev-1.16` | Optional routing hint via OpenRouter Decisions API |
| **Sessions** | `OCTO_SESSIONS_DIR` | `data/sessions` | Web UI sessions are stored here (without API keys) |
| **UI Port** | `OCTOPUSSY_PORT` | `8080` | Default web port |

---

## 6. Project Layout

```text
octopussy/
├── octopussy/             # Core platform code
│   ├── agents/            # ReACT, Plan-and-Execute, Reflection, Judge
│   ├── channels/          # Email, Telegram, Gateway
│   ├── config/            # System settings
│   ├── doctor/            # Self-diagnosis and repair engine
│   ├── efficiency/        # Tiered cache, Event bus
│   ├── help/              # Built-in manual
│   ├── i18n/              # Multi-language translations
│   ├── jev/               # Michael Stal's Jev System-1 Reflex Engine
│   ├── llm/               # LLM providers (Ollama, OpenRouter, Failover)
│   ├── mcp/               # MCP client & server, revision 2026-07-28 only
│   ├── memory/            # Working memory, Episodic memory, Karpathy Wiki
│   ├── multiagent/        # Supervisor, sequential, parallel, review, debate, blackboard, handoff
│   ├── multimodal/        # Speech and file attachments
│   ├── resilience/        # Circuit Breakers, Sagas, Backoff, Rate limiters
│   ├── scheduler/         # Scheduled and recurring task engine
│   ├── security/          # Agent harness, guardrails, RBAC, token budgets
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
