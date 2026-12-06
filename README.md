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
- **Instant Reflexes (Jev System-1):** Makes routing and tool decisions in less than 1 millisecond without waiting for slow AI models.
- **Karpathy LLM Wiki:** An organized markdown knowledge base that stores and interlinks everything the agents learn.
- **Model Context Protocol (MCP):** Connects to external tools and exposes its own tools via open standards.
- **Multi-Agent Teams:** Lets multiple agents collaborate using proven patterns (Pipelines, Shared Blackboards, Coordinator-Workers, and Hierarchical Trees).
- **Self-Healing Doctor:** Automatically diagnoses problems and repairs missing folders and settings on its own.
- **Modern Web Dashboard:** A dark cybernetic interface to chat with agents, inspect reasoning, and run tools.

---

## 2. Requirements

You only need:
- **Python 3.10, 3.11, or 3.12**
- A standard terminal or command prompt (Windows, macOS, or Linux).

*(No mandatory external database or complex services are required to run locally out of the box!)*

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
python3 -m octopussy.cli tools
```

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

Octopussy works out-of-the-box with sensible defaults. If you want to connect real cloud LLMs or channels, you can set standard environment variables:

| Setting | Environment Variable | Default | Purpose |
|---|---|---|---|
| **Data Directory** | `OCTOPUSSY_DATA_DIR` | `./data` | Where Wiki and Memory files are saved |
| **OpenRouter Key** | `OPENROUTER_API_KEY` | *(empty)* | For OpenRouter cloud LLM models |
| **Ollama URL** | `OLLAMA_BASE_URL` | `http://localhost:11434` | For local Ollama models |
| **Telegram Bot** | `TELEGRAM_BOT_TOKEN` | *(empty)* | For Telegram chat integration |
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
│   ├── mcp/               # Model Context Protocol 2.0 Client & Server (2026-07-28)
│   ├── memory/            # Working memory, Episodic memory, Karpathy Wiki
│   ├── multimodal/        # Speech and file attachments
│   ├── resilience/        # Circuit Breakers, Sagas, Backoff, Rate limiters
│   ├── scheduler/         # Scheduled and recurring task engine
│   ├── security/          # RBAC, Prompt Guardrails, Token budgets
│   ├── skills/            # AgentSkills.io specification and registry
│   ├── tools/             # Built-in tools and tool registry
│   ├── ui/                # Cybernetic Web Dashboard (HTML/CSS/JS)
│   └── workflows/         # Pipeline, Blackboard, Coordinator, Tree
├── tests/                 # Comprehensive unit & integration tests
├── README.md              # This guide for dummies
└── requirements.txt       # Python dependencies
```

Enjoy building with **Octopussy**! 🚀
