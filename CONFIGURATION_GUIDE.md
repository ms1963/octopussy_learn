# Octopussy Agentic AI Platform — Definitive Master Configuration & Extensibility Manual

> **Document Version:** 2.4.0-Enterprise  
> **Target Audience:** Non-technical End Users, Software Engineers, Systems Architects, and AI Researchers.  
> **Language:** English (United States)  
> **Platform Conformance:** POSA (Pattern-Oriented Software Architecture), GoF Design Patterns, AgentSkills.io, Model Context Protocol (MCP 2.0, 2026-07-28 Specification).

---

## Table of Contents
1. [Executive Summary & Architectural Philosophy](#1-executive-summary--architectural-philosophy)
2. [Tri-Tier Audience Guide: How to Read This Manual](#2-tri-tier-audience-guide-how-to-read-this-manual)
3. [Configuration Precedence & Hierarchy Engine](#3-configuration-precedence--hierarchy-engine)
4. [Master Configuration Reference: `octopussy.json`](#4-master-configuration-reference-octopussyjson)
   - 4.1 System & Environment Block
   - 4.2 Large Language Model (LLM) Orchestration Block
   - 4.3 Michael Stal's Jev System-1 Calibrated Decision Block
   - 4.4 Model Context Protocol (MCP) Subsystem Block
   - 4.5 Andrey Karpathy's LLM Wiki & Memory Subsystem Block
   - 4.6 Security, Guardrails & Token Budget Governance Block
   - 4.7 Agent Harness Block (`harness`)
   - 4.8 Polyglot Tools, Agent Skills & Self-Learning (`tools_dirs`, `skills_dirs`, `learning`)
5. [Interactive Cybernetic Web Console Manual](#5-interactive-cybernetic-web-console-manual)
   - 5.1 Hands-Free Continuous Voice Assistant (STT / TTS)
   - 5.2 Jev Reflex Tri-State Controller
   - 5.3 Dynamic Session Context & Multi-Tenancy Manager
   - 5.4 LLM Model Switcher Modal (Hot-Swapping)
6. [Comprehensive Frequently Asked Questions (FAQ) & Developer Playbook](#6-comprehensive-frequently-asked-questions-faq--developer-playbook)
   - [FAQ 1: Integrating New & Custom LLM Providers (LM Studio, llama.cpp, LocalAI, ChatLLM)](#faq-1-integrating-new--custom-llm-providers)
   - [FAQ 2: Connecting External Tools via the Model Context Protocol 2.0 (MCP 2.0, 2026-07-28 Spec)](#faq-2-connecting-external-tools-via-the-model-context-protocol-mcp)
   - [FAQ 3: Authoring & Registering Custom Built-in Agent Tools](#faq-3-authoring--registering-custom-built-in-agent-tools)
   - [FAQ 4: Enterprise Application Integration via Channel Adapters (Google Calendar, WhatsApp, Markdown Diagrams)](#faq-4-enterprise-application-integration-via-channel-adapters)
   - [FAQ 5: Authoring, Importing, and Managing Agent Skills (AgentSkills.io Standard)](#faq-5-authoring-importing-and-managing-agent-skills)
   - [FAQ 6: Customizing the UI Aesthetics & Color Scheme Design Tokens](#faq-6-customizing-the-ui-aesthetics--color-scheme-design-tokens)
   - [FAQ 7: Exhaustive Matrix of Platform Configurations & Runtime Mutation](#faq-7-exhaustive-matrix-of-platform-configurations--runtime-mutation)
   - [FAQ 8: Deep Dive into Octopussy's Core Python Packages & Codebase Modification](#faq-8-deep-dive-into-octopussys-core-python-packages--codebase-modification)
   - [FAQ 9: Executing, Extending, and Automating the Test Suite](#faq-9-executing-extending-and-automating-the-test-suite)
7. [Operational Troubleshooting & Diagnostic Triage](#7-operational-troubleshooting--diagnostic-triage)

---

## 1. Executive Summary & Architectural Philosophy

Octopussy is an enterprise-grade autonomous agentic runtime engineered upon time-tested principles from **Pattern-Oriented Software Architecture (POSA)** volumes 1 through 5, augmented with the classic Gang of Four (GoF) structural and behavioral patterns. Unlike toy frameworks that depend on monolithic black-box libraries, Octopussy is designed with zero external third-party dependencies required for baseline operation. It includes in-tree, hardened implementations of HTTP clients, YAML parsers, JSON-RPC engines, circuit breakers, rate limiters, sagas, and memory banks.

The platform embraces a hybrid **System-1 (Fast Reflex) and System-2 (Slow Deliberation)** cognitive architecture:
- **System-1 (Jev Reflex Engine):** Developed around Michael Stal's calibrated decision formulations, this sub-millisecond fast path ($<0.15\,\text{ms}$) classifies queries and executes cached, deterministic, or algorithmic tools immediately without invoking costly GPU inference.
- **System-2 (Agent Deliberation Runtime):** When confidence is low or tasks require multi-step decomposition, Octopussy activates ReACT, Plan-and-Execute, Coordinator-Worker, Blackboard, or Tree-of-Thought reasoning workflows backed by Large Language Models.

---

## 2. Tri-Tier Audience Guide: How to Read This Manual

This manual is intentionally designed to serve three distinct reader profiles simultaneously:

### Track 1: Non-Technical Users (No Coding or AI Background)
- **Goal:** You want to run Octopussy on your laptop or office workstation, speak to it via voice, ask questions, have it read files, and switch models using simple buttons.
- **Where to focus:** 
  - Read [Section 4](#4-master-configuration-reference-octopussyjson) for simple explanations of what settings mean (e.g., what an API key is).
  - Read [Section 5](#5-interactive-cybernetic-web-console-manual) to learn how to click the Voice button, change models, and understand what the screen displays.
  - In [Section 6 (FAQ)](#6-comprehensive-frequently-asked-questions-faq--developer-playbook), look for the beginner-friendly "Plain English Explanation" boxes provided at the start of each question.

### Track 2: Professional Software Developers (No AI / LLM Background)
- **Goal:** You understand Python, REST APIs, JSON, Docker, and Linux, but terms like "Temperature", "Context Window", "Tokens", and "ReACT" are unfamiliar.
- **Where to focus:**
  - Read [Section 3](#3-configuration-precedence--hierarchy-engine) to understand how settings resolve from JSON, environment variables, and REST APIs.
  - Read [Section 4](#4-master-configuration-reference-octopussyjson) to grasp how models and memory caches are parameterized.
  - Focus heavily on [FAQ 1](#faq-1-integrating-new--custom-llm-providers), [FAQ 3](#faq-3-authoring--registering-custom-built-in-agent-tools), [FAQ 4](#faq-4-enterprise-application-integration-via-channel-adapters), and [FAQ 8](#faq-8-deep-dive-into-octopussys-core-python-packages--codebase-modification) to learn how to write custom tools, adapters, and inspect the codebase.

### Track 3: AI Engineers & Systems Architects
- **Goal:** You are building enterprise multi-agent pipelines, custom fine-tuned model orchestrations, MCP servers, and fault-tolerant agentic workflows.
- **Where to focus:**
  - Read the POSA pattern mappings in [Section 1](#1-executive-summary--architectural-philosophy) and [Section 3](#3-configuration-precedence--hierarchy-engine).
  - Review the mathematical scaling formulation in [Section 4.3](#43-michael-stals-jev-system-1-calibrated-decision-block).
  - Master [FAQ 1](#faq-1-integrating-new--custom-llm-providers), [FAQ 2](#faq-2-connecting-external-tools-via-the-model-context-protocol-mcp), and [FAQ 5](#faq-5-authoring-importing-and-managing-agent-skills) for custom inference endpoints, MCP JSON-RPC protocol specifics, and AgentSkills.io schemas.

---

## 3. Configuration Precedence & Hierarchy Engine

Octopussy utilizes a 4-tier hierarchical configuration resolver implemented in `octopussy.config.OctopussyConfig`. When a setting is requested, Octopussy checks sources in the following strict order of priority:

```
+-------------------------------------------------------------------------------+
| Tier 1: In-Memory / Session Overrides (Highest Priority)                      |
| Set dynamically via UI Modals (e.g., Cmd+L) or REST API (/api/session/config)  |
+---------------------------------------+---------------------------------------+
                                        |
+---------------------------------------v---------------------------------------+
| Tier 2: Process Environment Variables                                         |
| Set in .env file, Docker compose, or OS shell (e.g., OPENROUTER_API_KEY)      |
+---------------------------------------+---------------------------------------+
                                        |
+---------------------------------------v---------------------------------------+
| Tier 3: Static Configuration File                                             |
| Loaded from octopussy.json or path specified by OCTOPUSSY_CONFIG              |
+---------------------------------------+---------------------------------------+
                                        |
+---------------------------------------v---------------------------------------+
| Tier 4: In-Tree Hardcoded Defaults (Lowest Priority / Safety Net)             |
| Zero-dependency defaults embedded inside Python dataclass definitions         |
+-------------------------------------------------------------------------------+
```

### Why this matters:
- If you specify `provider: "openrouter"` in `octopussy.json`, but in your terminal you run `export OCTO_LLM_PROVIDER="ollama"`, Octopussy will use **Ollama** because Tier 2 overrides Tier 3.
- If you subsequently open the Web Console, press **`Cmd+L`**, and change the model to `anthropic/claude-3.5-sonnet` for your current workspace, Octopussy will use Claude for that specific session because Tier 1 overrides Tier 2.

---

## 4. Master Configuration Reference: `octopussy.json`

The file `octopussy.json` in the root folder controls every subsystem. Below is the complete configuration file:

```json
{
  "system": {
    "log_level": "INFO",
    "plugins_dir": "plugins"
  },
  "llm": {
    "provider": "openrouter",
    "model": "gpt-4o-mini",
    "base_url": "https://openrouter.ai/api/v1",
    "api_key": null,
    "fallback_provider": "ollama",
    "fallback_model": "ollama/gemma4:12b",
    "temperature": 0.7,
    "max_tokens": 2048
  },
  "jev": {
    "enabled": true,
    "mode": "system1",
    "confidence_threshold": 0.85,
    "temperature_scaling": 1.2,
    "calibration_window": 100,
    "fast_path_intents": ["calculation", "query_status", "wiki_search", "help"]
  },
  "mcp": {
    "enabled": true,
    "protocol_version": "2026-07-28",
    "servers": [
      {
        "name": "polyglot-examples",
        "transport": "stdio",
        "command": ["python3", "-m", "octopussy.mcp", "--tools-dir", "examples/polyglot_tools"],
        "protocol_version": "2026-07-28",
        "timeout": 30
      },
      {
        "name": "remote-tools-service",
        "transport": "http",
        "url": "http://127.0.0.1:8765/mcp",
        "auth_token_env": "OCTOPUSSY_MCP_TOKEN",
        "protocol_version": "2026-07-28",
        "timeout": 30
      }
    ]
  },
  "harness": {
    "max_risk": "moderate",
    "deny_tools": [],
    "max_tool_calls": 25,
    "max_output_chars": 20000
  },
  "tools_dirs": ["tools"],
  "skills_dirs": ["skills", "data/skills"],
  "learning": {
    "enabled": true,
    "auto_approve": false,
    "allow_scripts": false
  },
  "memory": {
    "wiki_dir": "data/wiki",
    "auto_synthesis": true
  },
  "security": {
    "enforce_rbac": true,
    "global_token_budget": 500000,
    "per_user_token_budget": 25000,
    "redact_pii_and_secrets": true
  }
}
```

---

### 4.1 System & Environment Block (`system`)

```json
"system": {
  "log_level": "INFO",
  "plugins_dir": "plugins"
}
```

- **`log_level`** *(string, default: `"INFO"`)*:  
  Controls how much diagnostic information is printed to the terminal console and log files.
  - **Non-Technical Explanation:** Think of this as the "verbosity slider". If everything works, `"INFO"` is quiet and clean. If you are experiencing problems, change this to `"DEBUG"` to see every message sent and received.
  - **Developer Details:** Maps to Python standard library `logging.getLevelName()`. Allowed values: `"DEBUG"`, `"INFO"`, `"WARNING"`, `"ERROR"`, `"CRITICAL"`.
- **`plugins_dir`** *(string, default: `"plugins"`)*:  
  The directory from which Octopussy dynamically loads external agent scripts, tools, and extensions at startup using Python's `importlib`.

---

### 4.2 Large Language Model (LLM) Orchestration Block (`llm`)

```json
"llm": {
  "provider": "openrouter",
  "model": "gpt-4o-mini",
  "base_url": "https://openrouter.ai/api/v1",
  "api_key": null,
  "fallback_provider": "ollama",
  "fallback_model": "ollama/gemma4:12b",
  "temperature": 0.7,
  "max_tokens": 2048
}
```

- **`provider`** *(string, default: `"openrouter"`)*:  
  The primary brain used by the agents.
  - Supported options: `"openrouter"`, `"ollama"`, `"openai"`, or any custom OpenAI-compatible endpoint.
  - **Plain English:** Tells Octopussy where to send your text. `"openrouter"` sends it to high-end cloud AI models; `"ollama"` sends it to a free AI model running locally on your own computer.
- **`model`** *(string, default: `"gpt-4o-mini"`)*:  
  The exact name of the AI model.
  - For OpenRouter: `"openai/gpt-4o-mini"`, `"anthropic/claude-3.5-sonnet"`, `"meta-llama/llama-3.1-70b-instruct"`.
  - For Ollama: `"llama3.1:8b"`, `"mistral:7b"`, `"gemma2:9b"`.
- **`base_url`** *(string, default: `"https://openrouter.ai/api/v1"`)*:  
  The network address of the LLM service. If running Ollama, this is `http://localhost:11434`.
- **`api_key`** *(string or null, default: `null`)*:  
  Your private secret password for cloud providers. It is strongly recommended to leave this as `null` in the JSON file and set the environment variable `export OPENROUTER_API_KEY="sk-or-v1-..."` instead, preventing accidental exposure in source control.
- **`fallback_provider` & `fallback_model`** *(string, default: `"ollama"` & `"ollama/gemma4:12b"`)*:  
  **The Enterprise Failover Safety Net.** If OpenRouter goes down, experiences an outage, or your internet drops, Octopussy automatically shifts inference to this local provider without crashing your agent sessions.
- **`temperature`** *(float, default: `0.7`)*:  
  Controls randomness and creativity in responses.
  - $0.0$: Perfectly deterministic and logical. Best for coding, math, and structured data extraction.
  - $0.7$: Balanced. Best for general conversations and agent problem solving.
  - $1.0+$: Highly creative, but higher chance of hallucinations.
- **`max_tokens`** *(integer, default: `2048`)*:  
  The maximum length of an individual response generated by the model. 1 token $\approx$ 0.75 English words.

---

### 4.3 Michael Stal's Jev System-1 Calibrated Decision Block (`jev`)

```json
"jev": {
  "enabled": true,
  "mode": "system1",
  "confidence_threshold": 0.85,
  "temperature_scaling": 1.2,
  "calibration_window": 100,
  "fast_path_intents": ["calculation", "query_status", "wiki_search", "help"]
}
```

- **`enabled`** *(boolean, default: `true`)*:  
  Activates or deactivates the Jev reflex engine entirely.
- **`mode`** *(string, default: `"system1"`)*:  
  - `"system1"`: Normal operation. Requests with high confidence bypass the LLM and execute instantly.
  - `"bypass"`: Forces all requests to go through the slow, deep System-2 LLM agent loop.
- **`confidence_threshold`** *(float, default: `0.85`)*:  
  Confidence score ($0.0$ to $1.0$) required for Jev to execute a tool directly. If confidence is below $0.85$, Octopussy hands the task over to the full ReACT agent deliberation loop.
- **`temperature_scaling`** *(float, default: `1.2`)*:  
  Applies Platt scaling / temperature calibration to raw model logits to prevent overconfidence:
  $$\hat{P}(Y=y \mid X=x) = \frac{e^{z_y / T}}{\sum_j e^{z_j / T}}$$
- **`fast_path_intents`** *(list of strings)*:  
  User intent categories allowed to trigger immediate reflex execution (e.g. basic math calculations, system diagnostics, checking wiki articles, or viewing manuals).

---

### 4.4 Model Context Protocol (MCP) Subsystem Block (`mcp`)

```json
"mcp": {
  "enabled": true,
  "servers": [
    {
      "name": "polyglot-examples",
      "transport": "stdio",
      "command": ["python3", "-m", "octopussy.mcp", "--tools-dir", "examples/polyglot_tools"]
    },
    {
      "name": "remote-tools-service",
      "transport": "http",
      "url": "http://127.0.0.1:8765/mcp",
      "auth_token_env": "OCTOPUSSY_MCP_TOKEN"
    }
  ]
}
```

- **`enabled`** *(boolean, default: `true`)*:  
  Enables Anthropic's open Model Context Protocol standard.
- **`servers`** *(list of objects)*:  
  List of external tool servers to connect with:
  - **`transport: "stdio"`**: Runs a local binary or script as a child process and communicates via standard input/output (e.g., Node.js packages via `npx`, Python scripts via `python`).
  - **`transport: "http"`**: Streamable HTTP: one JSON-RPC request per HTTP POST to the `url`. The old value `"http_sse"` still loads and maps to `"http"`.
  - **`auth_token_env`**: name of the environment variable that holds the bearer token. Keep tokens out of the file.
- **`protocol_version`**: Octopussy speaks only MCP **2026-07-28**. Any other value produces a warning and gets ignored. Servers that need the old `initialize` handshake (revisions up to 2025-11-25) do not work with Octopussy.
- **Commands:** `octopussy tools --mcp` lists the tools of all configured servers; `python -m octopussy.mcp [--http]` runs Octopussy itself as a 2026-07-28 server.

---

### 4.5 Andrey Karpathy's LLM Wiki & Memory Subsystem Block (`memory`)

```json
"memory": {
  "wiki_dir": "data/wiki",
  "auto_synthesis": true
}
```

- **`wiki_dir`** *(string, default: `"data/wiki"`)*:  
  The directory on disk where Octopussy maintains its persistent knowledge graph. Articles are stored as standard, human-readable Markdown files alongside an `INDEX.md` catalog.
- **`auto_synthesis`** *(boolean, default: `true`)*:  
  When set to `true`, agents automatically distill recurring patterns, user preferences, and solutions into wiki articles at the end of successful multi-step executions.

---

### 4.6 Security, Guardrails & Token Budget Governance Block (`security`)

```json
"security": {
  "enforce_rbac": true,
  "global_token_budget": 500000,
  "per_user_token_budget": 25000,
  "redact_pii_and_secrets": true
}
```

- **`enforce_rbac`** *(boolean, default: `true`)*:  
  Enforces Role-Based Access Control. Tools that can execute shell commands, alter system files, or restart services are restricted to administrative sessions.
- **`global_token_budget`** *(integer, default: `500000`)*:  
  Hard financial circuit breaker. Protects your API bill by terminating execution if total token consumption across all users exceeds this limit during the billing window.
- **`per_user_token_budget`** *(integer, default: `25000`)*:  
  Per-session ceiling to prevent run-away agent loops or accidental recursive calls from exhausting system resources.
- **`redact_pii_and_secrets`** *(boolean, default: `true`)*:  
  Scans all inputs and outputs for API keys, passwords, credit card numbers, and Personally Identifiable Information (PII), replacing them with `[REDACTED]` before saving to disk or logs.

---

### 4.7 Agent Harness Block (`harness`)

```json
"harness": {
  "max_risk": "moderate",
  "deny_tools": ["python_repl"],
  "max_tool_calls": 25,
  "max_output_chars": 20000
}
```

The harness wraps every agent run. Guardrails (prompt injection, secrets) stay on; configuration cannot turn them off.

- **`max_risk`** *(`"safe"`, `"moderate"` or `"dangerous"`, default `"moderate"`)*: tools up to this risk run directly. Tools above it need a human approval (the CLI asks on the console; `octopussy agent --allow <tool>` approves one tool up front). Without an approver such calls get refused.
- **`deny_tools`** *(list)*: tools no agent may call. Deny wins over every allowlist.
- **`max_tool_calls`** *(integer)*: budget per agent run.
- **`max_output_chars`** *(integer)*: longer tool output gets truncated before the model sees it.
- Always active: secret-exfiltration check on tool arguments (for tools that are not `safe`), wrapping of tool output and agent messages as untrusted data, audit log entries `tool_call` in the logger `octopussy.harness`.

### 4.8 Polyglot Tools, Agent Skills & Self-Learning

```json
"tools_dirs": ["tools"],
"skills_dirs": ["skills", "data/skills"],
"learning": {"enabled": true, "auto_approve": false, "allow_scripts": false}
```

- **`tools_dirs`**: folders with polyglot tools. Each sub-folder holds a `tool.json` (name, description, inputSchema, command, optional build, risk, timeout) and a program in any language. Create one with `octopussy tools new <name> --lang python|node|bash|c`.
- **`skills_dirs`**: folders with Agent Skills (`<name>/SKILL.md`, agentskills.io format). `data/skills` holds self-learned skills.
- **`learning.enabled`**: after a successful run the agent may propose a new skill (`propose_skill`).
- **`learning.auto_approve`**: `false` keeps proposals in `data/skills/_pending` until `octopussy skills approve <name>`. Keep it `false`.
- **`learning.allow_scripts`**: enables `run_skill_script` (risk `dangerous`, so it still needs an approval).

---

## 5. Interactive Cybernetic Web Console Manual

When you run `python3 -m octopussy.cli ui`, Octopussy launches its web application at `http://localhost:8080`.

```
+----------------------------------------------------------------------------------------------------+
|  OCTOPUSSY AGENTIC PLATFORM       [● ACTIVE: OpenRouter (gpt-4o-mini)]  [⚡ JEV: ENABLED]  [SESSION: 1]  |
+----------------------------------------------------------------------------------------------------+
|  LEFT PANEL: SYSTEM STATUS        |  CENTER PANEL: INTERACTIVE CONSOLE                             |
|  - CPU / Memory Health Monitor    |  +-----------------------------------------------------------+  |
|  - Active LLM Provider Details    |  | [🎙️ Voice: OFF]  [⏰ Scheduler]  [🔌 Adapters]  [⚙️ LLM]     |  |
|  - Jev System-1 Calibrator        |  +-----------------------------------------------------------+  |
|  - Registered Tools (20)          |  | Feed: Agent reasoning bubbles, tool outputs, & diagrams   |  |
|  - MCP Connected Servers (2)      |  |                                                           |  |
|                                   |  |                                                           |  |
|  WORKSPACE SESSIONS [CONCURRENT]  |  +-----------------------------------------------------------+  |
|  [+ New Session]                  |  | Task Input: [ Enter instruction...            ] [EXECUTE] |  |
|  > default (active)               |  +-----------------------------------------------------------+  |
+-----------------------------------+----------------------------------------------------------------+
```

### 5.1 Hands-Free Continuous Voice Assistant (STT / TTS)

Located in the top toolbar of the Interactive Console:
- **Button Element:** `#voice-btn`
- **States:**
  1. **`🎙️ Voice: OFF`** *(Default)*: Voice recognition and speech synthesis are inactive.
  2. **`🔴 Voice: ON (Listening)`** *(Active)*: The browser listens continuously to your microphone. When you stop speaking, your words are automatically placed into the task bar and dispatched to the agent.
  3. **`🔊 Voice: SPEAKING`** *(Synthesizing)*: When the agent completes its work, it reads its response aloud. The microphone is paused while speaking to prevent the computer from listening to its own voice.
- **Troubleshooting:**
  - *Microphone prompt doesn't show:* Ensure you are using **Google Chrome**, **Microsoft Edge**, or **Apple Safari**. Firefox disables the Web Speech API by default.
  - *Browser security:* Browsers require either `http://localhost` or a valid `https://` connection to access the microphone.

### 5.2 Jev Reflex Tri-State Controller

Clicking the **Jev Reflex Engine** card in the left sidebar cycles through three operational states:
1. **`ENABLED` (Glowing Cyan):** Full hybrid operation. Simple questions and calculations resolve in $<0.15\,\text{ms}$.
2. **`BYPASS` (Warm Amber):** Overrides the fast path. Useful when testing how the LLM reasons through simple problems from scratch.
3. **`UNAVAILABLE` (Rose Red):** Completely disconnects the Jev engine.

### 5.3 Dynamic Session Context & Multi-Tenancy Manager

Under **Concurrent Sessions** in the left sidebar:
- **Collapse/Expand:** Click the header to fold the panel when screen space is limited.
- **`[CONCURRENT: ON/OFF]` Toggle:**
  - `ON`: Each session maintains completely independent working memory, isolated scratchpads, and separate chat histories.
  - `OFF`: Single-session mode. All tabs and windows share the same conversation context.
- **`+ New Session`:** Spawns an isolated agent workspace.

### 5.4 LLM Model Switcher Modal (Hot-Swapping)

Press **`Cmd+L`** (macOS) or **`Ctrl+L`** (Windows/Linux) anywhere in the console:
- Instantly switch models (e.g. from `gpt-4o-mini` to `claude-3.5-sonnet` or local `llama3.1`).
- Adjust temperature on the fly without restarting the server or dropping active jobs.

---

## 6. Comprehensive Frequently Asked Questions (FAQ) & Developer Playbook

---

### FAQ 1: Integrating New & Custom LLM Providers
*(LM Studio, llama.cpp, LocalAI, ChatLLM, vLLM)*

> **Plain English Explanation (For Beginners):**  
> If you have a program on your computer that runs AI models (like LM Studio or llama.cpp), it has an "OpenAI-compatible server" switch. When you turn that switch on, it pretends to be OpenAI. Because Octopussy already knows how to talk to OpenAI, you only need to tell Octopussy the local web address of your program.

#### Architectural Overview
Octopussy's LLM layer is designed according to the **POSA Strategy and Abstract Factory patterns**. Any inference engine exposing a REST endpoint adhering to the OpenAI `/v1/chat/completions` specification can be bound into Octopussy either via zero-code configuration or via a specialized Python driver class.

#### Method 1: Zero-Code Configuration via `octopussy.json` (Recommended)
Local inference software like LM Studio, llama.cpp server, and Ollama all expose standard endpoints:
1. Start your local server (e.g., LM Studio on port `1234`).
2. Open `octopussy.json` and configure the `llm` block:
   ```json
   "llm": {
     "provider": "openrouter",
     "base_url": "http://localhost:1234/v1",
     "model": "your-loaded-model-name",
     "api_key": "not-needed",
     "fallback_provider": "ollama",
     "fallback_model": "ollama/gemma4:12b"
   }
   ```
3. Alternatively, export environment variables in your terminal before starting Octopussy:
   ```bash
   export OCTO_LLM_PROVIDER="openrouter"
   export OPENROUTER_BASE_URL="http://localhost:1234/v1"
   export OPENROUTER_API_KEY="lm-studio"
   python3 -m octopussy.cli ui
   ```

#### Method 2: Writing a Custom Python Provider Class
If your model requires custom request serialization, non-standard headers, or proprietary authentication:
1. Create a new provider file: `octopussy/llm/lmstudio.py`:
   ```python
   import time
   import json
   from typing import List, Iterator, Optional
   from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse
   from octopussy.utils import http as requests

   class LMStudioProvider(BaseLLMProvider):
       """Custom LLM driver for local LM Studio instances."""
       def __init__(self, model: str = "local-model", base_url: str = "http://localhost:1234/v1", timeout: int = 60):
           self.model = model
           self.base_url = base_url.rstrip("/")
           self.timeout = timeout

       def get_model_name(self) -> str:
           return f"lmstudio/{self.model}"

       def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
           url = f"{self.base_url}/chat/completions"
           payload = {
               "model": self.model,
               "messages": [{"role": m.role, "content": m.content} for m in messages],
               "temperature": kwargs.get("temperature", 0.7),
               "max_tokens": kwargs.get("max_tokens", 2048)
           }
           start = time.perf_counter()
           resp = requests.post(url, json=payload, timeout=self.timeout)
           resp.raise_for_status()
           latency = (time.perf_counter() - start) * 1000.0
           data = resp.json()

           content = data["choices"][0]["message"]["content"]
           usage = data.get("usage", {})
           prompt_tokens = usage.get("prompt_tokens", 0)
           completion_tokens = usage.get("completion_tokens", 0)

           return LLMResponse(
               content=content,
               model=self.model,
               provider="lmstudio",
               prompt_tokens=prompt_tokens,
               completion_tokens=completion_tokens,
               total_tokens=prompt_tokens + completion_tokens,
               latency_ms=round(latency, 2),
               raw_response=data
           )

       def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
           url = f"{self.base_url}/chat/completions"
           payload = {
               "model": self.model,
               "messages": [{"role": m.role, "content": m.content} for m in messages],
               "stream": True
           }
           resp = requests.post(url, json=payload, stream=True, timeout=self.timeout)
           resp.raise_for_status()
           for line in resp.iter_lines():
               if not line:
                   continue
               line_str = line.decode("utf-8") if isinstance(line, bytes) else line
               if line_str.startswith("data: "):
                   chunk_str = line_str[6:].strip()
                   if chunk_str == "[DONE]":
                       break
                   try:
                       delta = json.loads(chunk_str)["choices"][0].get("delta", {})
                       if "content" in delta:
                           yield delta["content"]
                   except Exception:
                       continue
   ```
2. Register the provider in `octopussy/llm/factory.py`:
   ```python
   from octopussy.llm.lmstudio import LMStudioProvider

   # Inside create_llm_provider():
   elif cfg.llm.provider.lower() == "lmstudio":
       primary = LMStudioProvider(
           model=cfg.llm.model,
           base_url=cfg.llm.base_url or "http://localhost:1234/v1"
       )
   ```

---

### FAQ 2: Connecting External Tools via the Model Context Protocol 2.0 (MCP 2.0, 2026-07-28 Spec)

> **Plain English Explanation (For Beginners):**  
> The Model Context Protocol (MCP) works like a USB port for AI agents. Instead of writing custom code every time you want an agent to read your files, access a GitHub repository, or search a database, you point Octopussy to an "MCP server". Octopussy plugs into it and automatically gains those new superpowers.

#### MCP Architecture in Octopussy
Octopussy implements a JSON-RPC 2.0 client and server for MCP revision **2026-07-28** and no other revision (`octopussy/mcp/`). The revision is stateless: no `initialize`/`ping` handshake; every request carries the protocol version and client capabilities in `params._meta`, and `server/discover` lists the versions a server supports. Two transports:
1. **`stdio` (Standard Input/Output):** Launches a subprocess and exchanges newline-delimited JSON-RPC messages.
2. **`http` (Streamable HTTP):** One JSON-RPC request per HTTP POST, with the headers `MCP-Protocol-Version` and `Mcp-Method`.

The client imports each tool with name, description and `inputSchema`; the ReACT agent passes all three to the model. Output of MCP tools counts as untrusted data.

Interoperability: tested in both directions against the official Python SDK `mcp` 2.4.1 (stdio and HTTP). Servers that only speak older revisions (many `npx @modelcontextprotocol/server-*` packages up to now) answer with an error and stay unconnected.

#### Step-by-Step Configuration Tutorial:
To connect a local filesystem explorer and a remote GitHub server:
1. Open `octopussy.json`.
2. Locate the `"mcp"` section and populate the `"servers"` array:
   ```json
   "mcp": {
     "enabled": true,
     "servers": [
       {
         "name": "polyglot-examples",
         "transport": "stdio",
         "command": ["python3", "-m", "octopussy.mcp", "--tools-dir", "examples/polyglot_tools"]
       },
       {
         "name": "enterprise-crm",
         "transport": "http",
         "url": "https://mcp.internal.company.com/mcp",
         "auth_token_env": "CRM_MCP_TOKEN"
       }
     ]
   }
   ```
3. Check the connection and restart Octopussy:
   ```bash
   python3 -m octopussy.cli tools --mcp
   python3 -m octopussy.cli ui
   ```
4. **Verification:** Inspect the left sidebar under **Connected MCP Tools**. You will see the total count increase, and the tools (e.g., `github_create_issue`, `github_search_repositories`, `read_file`) will appear in the registered tools catalog.

---

### FAQ 3: Authoring & Registering Custom Built-in Agent Tools

> **Plain English Explanation (For Beginners):**  
> An "Agent Tool" is a Python function that the AI is permitted to execute. When the user asks "What is the temperature in Munich?", the AI cannot know unless it has a weather tool. By writing a Python function and adding `@tool` above it, Octopussy reads the function's description and lets the AI use it automatically.

#### The Tool Protocol
Every Octopussy tool is managed by `octopussy/tools/registry.py`. The system extracts documentation, parameter names, and type annotations directly from your Python function and translates them into an OpenAI function-calling schema.

#### Step-by-Step Guide: Adding a Weather & Currency Tool
1. Open `octopussy/tools/builtin.py` (or create a file in `plugins/`).
2. Add your function using the `@tool` decorator:
   ```python
   from octopussy.tools.base import tool
   from octopussy.utils import http as requests

   @tool(
       name="get_current_weather",
       description="Fetch the current real-world weather and temperature for any city."
   )
   def get_current_weather(city: str, units: str = "metric") -> str:
       """
       Lookup weather for a given city name.
       :param city: The name of the city, e.g. 'Munich', 'New York'
       :param units: Temperature units: 'metric' (Celsius) or 'imperial' (Fahrenheit)
       """
       # In production, call Open-Meteo or another free weather API:
       try:
           # Open-Meteo geocoding & forecast:
           geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1"
           res = requests.get(geo_url, timeout=5).json()
           if not res.get("results"):
               return f"Could not find coordinates for city: {city}"
           lat = res["results"][0]["latitude"]
           lon = res["results"][0]["longitude"]

           w_url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current_weather=true"
           w_data = requests.get(w_url, timeout=5).json()
           curr = w_data.get("current_weather", {})
           temp = curr.get("temperature")
           wind = curr.get("windspeed")
           return f"Current weather in {city}: {temp}°C, Wind Speed: {wind} km/h"
       except Exception as e:
           return f"Weather service error: {str(e)}"
   ```
3. Test your tool immediately via the CLI without starting the UI:
   ```bash
   python3 -m octopussy.cli run "What is the current weather in Munich?"
   ```
4. The agent will formulate a plan, observe the `get_current_weather` tool, invoke it, parse the returned temperature, and respond with a natural language summary.

---

### FAQ 4: Enterprise Application Integration via Channel Adapters
*(Google Calendar, WhatsApp, Markdown Diagrams)*

> **Plain English Explanation (For Beginners):**  
> Channel Adapters connect Octopussy to the outside world. Instead of only using a web browser, adapters allow Octopussy to send WhatsApp messages, schedule meetings in your Google Calendar, or draw flowcharts and system diagrams in the chat window.

#### Architecture: POSA Gateway & Adapter Patterns
The package `octopussy/channels/` encapsulates bidirectional translation between external event streams and the internal Octopussy EventBus.

#### 1. Google Calendar Integration
1. Create `octopussy/channels/google_calendar.py`:
   ```python
   import datetime
   from typing import List, Dict, Any
   from octopussy.tools.base import tool

   class GoogleCalendarService:
       """Encapsulates Google Calendar OAuth2 and Event Management."""
       def __init__(self, service_account_file: str):
           self.service_account_file = service_account_file

       def list_upcoming_events(self, max_results: int = 5) -> List[Dict[str, Any]]:
           # Real implementation connects via google-api-python-client:
           return [
               {"summary": "Sprint Planning", "start": "2026-12-05T09:00:00Z"},
               {"summary": "Architecture Review", "start": "2026-12-05T14:00:00Z"}
           ]

       def schedule_event(self, summary: str, start_time: str, duration_minutes: int = 30) -> str:
           return f"Meeting '{summary}' scheduled successfully for {start_time}."

   # Register as Agent Tools:
   @tool(name="calendar_list_events", description="View upcoming calendar appointments.")
   def calendar_list_events(count: int = 5) -> str:
       svc = GoogleCalendarService("credentials.json")
       events = svc.list_upcoming_events(count)
       return "\n".join([f"- {e['summary']} at {e['start']}" for e in events])

   @tool(name="calendar_schedule_meeting", description="Book a new calendar meeting.")
   def calendar_schedule_meeting(title: str, start_iso: str, duration_mins: int = 30) -> str:
       svc = GoogleCalendarService("credentials.json")
       return svc.schedule_event(title, start_iso, duration_mins)
   ```

#### 2. WhatsApp Gateway Adapter
1. Create `octopussy/channels/whatsapp_adapter.py`:
   ```python
   from octopussy.channels.gateway import BaseChannelAdapter
   from octopussy.utils import http as requests

   class WhatsAppAdapter(BaseChannelAdapter):
       """Connects Octopussy to WhatsApp Cloud API via Webhooks."""
       def __init__(self, phone_number_id: str, access_token: str):
           self.phone_number_id = phone_number_id
           self.access_token = access_token

       def send_message(self, recipient_phone: str, message_text: str) -> bool:
           url = f"https://graph.facebook.com/v18.0/{self.phone_number_id}/messages"
           headers = {
               "Authorization": f"Bearer {self.access_token}",
               "Content-Type": "application/json"
           }
           payload = {
               "messaging_product": "whatsapp",
               "to": recipient_phone,
               "type": "text",
               "text": {"body": message_text}
           }
           r = requests.post(url, json=payload, headers=headers, timeout=10)
           return r.status_code == 200

       def handle_incoming_webhook(self, webhook_payload: dict):
           """Dispatches incoming WhatsApp user message directly into agent session."""
           # Extracts user sender, task string, and routes to session manager:
           pass
   ```

#### 3. Interactive Markdown Drawing Tool (Mermaid.js Integration)
Octopussy's Web Console includes built-in vector graphics rendering. If an agent emits a fenced ````mermaid ```` code block, the frontend automatically transforms it into an SVG diagram.

To expose diagram authoring explicitly to agents, define this tool:
```python
@tool(name="generate_architecture_diagram", description="Draw system architecture flowcharts using Mermaid syntax.")
def generate_architecture_diagram(diagram_mermaid_code: str) -> str:
    """Pass valid Mermaid flowchart, sequence, or class diagram syntax."""
    return f"```mermaid\n{diagram_mermaid_code}\n```"
```

---

### FAQ 5: Authoring, Importing, and Managing Agent Skills
*(AgentSkills.io Standard)*

> **Plain English Explanation (For Beginners):**  
> A "Skill" is a recipe book for the AI. It tells the agent: "Here is your role, here are the steps to follow, and this is what a successful outcome looks like." You write it in a simple text file and drop it into a folder.

#### The Agent Skills Specification (agentskills.io)
A skill is a folder. Its only required file is `SKILL.md`: YAML frontmatter plus Markdown instructions. Optional sub-folders: `scripts/`, `references/`, `assets/`.

| Field | Required | Rule |
|-------|----------|------|
| `name` | yes | 1–64 characters, lowercase letters, digits and hyphens, no leading/trailing/double hyphen, equal to the folder name |
| `description` | yes | 1–1024 characters: what the skill does and when to use it |
| `license` | no | license name or file |
| `compatibility` | no | up to 500 characters, environment requirements |
| `metadata` | no | string-to-string map |
| `allowed-tools` | no | space-separated tool names (experimental) |

#### Sample Skill: `skills/security-review/SKILL.md`
```markdown
---
name: security-review
description: Review source code, configuration or a tool manifest for security problems. Use when the user asks for a security review or an audit.
license: MIT
metadata:
  author: octopussy
  version: "1.0"
allowed-tools: file_read file_list regex_search
---
# Security review
## Steps
1. Read the files in question with file_read.
2. Load `references/CHECKLIST.md` and go through every section that applies.
...
```

#### Progressive disclosure
The agent sees only `name` and `description` of every skill in its system prompt. It loads the full instructions with the tool `activate_skill`, single files with `read_skill_resource`, and runs scripts with `run_skill_script` (risk `dangerous`, only with `learning.allow_scripts`).

#### Commands
```bash
python3 -m octopussy.cli skills list
python3 -m octopussy.cli skills show security-review
python3 -m octopussy.cli skills validate skills/security-review
```

#### Self-learning
With `learning.enabled` the agent may call `propose_skill` after a task. The proposal passes name/format validation plus injection and secret checks and lands in `data/skills/_pending`. It becomes active only after a review:
```bash
python3 -m octopussy.cli skills pending
python3 -m octopussy.cli skills approve <name>     # repeats all checks
python3 -m octopussy.cli skills reject <name>
```

#### Using skills from Python
```python
from octopussy.skills.agentskills import SkillLibrary, validate_skill_dir

print(validate_skill_dir("skills/security-review"))   # [] = valid
library = SkillLibrary(["skills"])
print(library.catalog_prompt())
print(library.activate("security-review"))
```

---

### FAQ 6: Customizing the UI Aesthetics & Color Scheme Design Tokens

> **Plain English Explanation (For Beginners):**  
> You can completely change the look of Octopussy (from dark cybernetic to light office or matrix green) by editing a few color hex codes in a single CSS styling file.

#### Design Tokens in `octopussy/ui/static/styles.css`
Octopussy separates layout from aesthetic design tokens using CSS3 custom variables:

```css
:root {
  /* Surface and Background Palettes */
  --bg-deep: #07090e;         /* Deep canvas background */
  --bg-panel: #0d121d;        /* Sidebar cards and modal background */
  --bg-card: #131b2e;         /* Inner message bubbles */
  --bg-input: #111827;        /* Task input bar */

  /* Cybernetic Accent Palette */
  --accent-cyan: #38bdf8;     /* Primary brand cyan */
  --accent-cyan-glow: rgba(56, 189, 248, 0.25);
  --accent-purple: #a855f7;   /* Secondary agent deliberation accent */
  --accent-purple-glow: rgba(168, 85, 247, 0.25);

  /* Borders and Separators */
  --border-color: #1e293b;    /* High-contrast border color */
  --border-focus: #38bdf8;

  /* Typography */
  --text-main: #f1f5f9;       /* Bright legible foreground */
  --text-muted: #94a3b8;      /* Secondary metadata text */

  /* Semantic Status Indicators */
  --emerald: #10b981;        /* Connected / Active / Healthy */
  --amber: #f59e0b;          /* Bypass / Degraded / Warning */
  --red: #ef4444;            /* Offline / Error / Critical */
}
```

#### Pre-Built Themes:
- **Matrix Terminal Theme:** Set `--bg-deep: #000000;`, `--accent-cyan: #00ff66;`, `--text-main: #00ff66;`
- **Nordic Slate Theme:** Set `--bg-deep: #1e2430;`, `--bg-panel: #283141;`, `--accent-cyan: #88c0d0;`
- **Light Professional Theme:** Set `--bg-deep: #f8fafc;`, `--bg-panel: #ffffff;`, `--text-main: #0f172a;`, `--border-color: #cbd5e1;`

Changes take effect upon refreshing your web browser (no application restart required).

---

### FAQ 7: Exhaustive Matrix of Platform Configurations & Runtime Mutation

> **Plain English Explanation (For Beginners):**  
> This table shows every lever you can pull in Octopussy: from changing your password key to turning off automatic learning.

| Configuration Key | JSON Path | Environment Variable | Runtime UI Switchable? | Description |
|---|---|---|---|---|
| Primary Provider | `llm.provider` | `OCTO_LLM_PROVIDER` | Yes (`Cmd+L` Modal) | Sets active inference provider (`openrouter`, `ollama`) |
| Primary Model | `llm.model` | `OCTO_LLM_MODEL` | Yes (`Cmd+L` Modal) | Sets LLM model identifier |
| Base URL | `llm.base_url` | `OPENROUTER_BASE_URL` | Yes (`Cmd+L` Modal) | Target HTTP API host |
| API Secret Key | `llm.api_key` | `OPENROUTER_API_KEY` | Yes (`Cmd+L` Modal) | Secret authorization token |
| Fallback Provider | `llm.fallback_provider` | `OCTO_FALLBACK_PROVIDER` | No (Requires Restart) | Failover provider during outages |
| Fallback Model | `llm.fallback_model` | `OCTO_FALLBACK_MODEL` | No (Requires Restart) | Model for secondary failover |
| Temperature | `llm.temperature` | `OCTO_TEMPERATURE` | Yes (`Cmd+L` Modal) | Softmax randomness ($0.0 - 1.0$) |
| Max Token Length | `llm.max_tokens` | `OCTO_MAX_TOKENS` | Yes (`Cmd+L` Modal) | Generation turn budget ceiling |
| Jev Fast-Reflex | `jev.enabled` | `OCTO_JEV_ENABLED` | Yes (Click Jev Card) | Enables/Disables System-1 reflex engine |
| Jev Mode | `jev.mode` | `OCTO_JEV_MODE` | Yes (Click Jev Card) | Cycles `system1` $\leftrightarrow$ `bypass` |
| Jev Threshold | `jev.confidence_threshold`| `OCTO_JEV_THRESHOLD` | No (Requires Restart) | Confidence floor for fast-path execution |
| Model Context Protocol| `mcp.enabled` | `OCTO_MCP_ENABLED` | No (Requires Restart) | Enables external MCP tool bindings |
| Wiki Auto-Synthesis | `memory.auto_synthesis` | `OCTO_AUTO_SYNTHESIS` | No (Requires Restart) | Agents synthesize learnings into markdown wiki |
| Access Control (RBAC) | `security.enforce_rbac` | `OCTO_ENFORCE_RBAC` | No (Requires Restart) | Restricts sensitive tools to admin sessions |
| Global Token Limit | `security.global_token_budget` | `OCTO_GLOBAL_BUDGET` | No (Requires Restart) | Platform-wide financial safety ceiling |
| PII Data Masking | `security.redact_pii_and_secrets`| `OCTO_REDACT_PII` | No (Requires Restart) | Masks sensitive credentials from storage |

---

### FAQ 8: Deep Dive into Octopussy's Core Python Packages & Codebase Modification

> **Plain English Explanation (For Beginners):**  
> Octopussy is organized like a clean workshop with labeled drawers. If you want to change how tools work, you look in the `tools/` drawer. If you want to change memory, look in the `memory/` drawer.

#### Package Decomposition:
```
octopussy/
├── agents/         # Reasoning Strategies (ReACT, Plan-and-Execute, Reflection, Judge)
├── channels/       # Communication Gateways (Telegram, Email, Webhooks, WhatsApp)
├── config/         # Settings Dataclasses & Hierarchy Resolvers
├── doctor/         # Autonomous Health Check & Self-Repair Subsystem
├── efficiency/     # High-throughput EventBus & Multi-Tier Caching
├── extensions/     # Dynamic Plugin Manager
├── help/           # Built-in Documentation & System Manuals
├── i18n/           # Multi-language Locale Strings
├── jev/            # Michael Stal's Jev System-1 Calibrated Decision Engine
├── llm/            # Abstract LLM Providers, Failover Manager, & Mock Simulators
├── mcp/            # Model Context Protocol (MCP) JSON-RPC 2.0 Engine
├── memory/         # Karpathy LLM Wiki, Session Stores, & Working Scratchpads
├── multimodal/     # Audio STT/TTS & Vision Attachment Handlers
├── resilience/     # Circuit Breakers, Exponential Backoff, Rate Limiters, Sagas
├── scheduler/      # Autonomous Cron & Interval Background Worker
├── security/       # Token Budget Governance, Guardrails, & RBAC
├── skills/         # AgentSkills.io Specification & Skill Registry
├── tools/          # Core Tool Registry & 20+ Built-in Tools
├── ui/             # Web Application Server, Cybernetic HTML, CSS & app.js
├── utils/          # In-Tree Zero-Dependency HTTP (requests) & YAML Engines
└── workflows/      # POSA Multi-Agent Coordination (Master-Worker, Pipeline, Blackboard, Tree)
```

#### How to Safely Modify Code:
1. Every module is isolated with loose coupling. For example, editing `octopussy/resilience/circuit_breaker.py` will not break `octopussy/memory/wiki.py`.
2. When creating new agent reasoning patterns, inherit from `octopussy.agents.base.BaseAgent` and implement `execute(task: str) -> AgentResult`.

---

### FAQ 9: Executing, Extending, and Automating the Test Suite

> **Plain English Explanation (For Beginners):**  
> Tests are automated checkers that verify every single feature of Octopussy works properly. Running the test suite takes less than 20 seconds and gives you confidence that nothing was broken when making changes.

#### Running Tests:
Octopussy has zero external testing requirements. Run the test discovery engine using standard Python:
```bash
# Discover and run all 87 tests:
python3 -m unittest discover tests

# Or run with verbose per-test reporting:
python3 -m unittest discover tests -v

# Or run a targeted test file:
python3 -m unittest tests/test_llm_and_jev.py
```

#### Writing a New Unit Test:
Create a test file `tests/test_custom_tool.py`:
```python
import unittest
from octopussy.tools.registry import ToolRegistry
from octopussy.tools.base import tool

@tool(name="unit_converter", description="Convert kilometers to miles.")
def unit_converter(km: float) -> float:
    return km * 0.621371

class TestCustomTool(unittest.TestCase):
    def test_unit_converter(self):
        result = unit_converter(100.0)
        self.assertAlmostEqual(result, 62.1371, places=3)

if __name__ == "__main__":
    unittest.main()
```

---

## 7. Operational Troubleshooting & Diagnostic Triage

If Octopussy behaves unexpectedly, follow these four diagnostic triage steps:

1. **Run the Built-in Doctor:**
   ```bash
   python3 -m octopussy.cli doctor
   ```
   This executes an autonomous environment audit, verifying Python version compatibility, storage directory permissions, tool registries, and network reachability.

2. **Run Autonomous Self-Diagnosis & Auto-Repair:**
   ```bash
   python3 -m octopussy.cli self-diagnose
   ```
   If damaged memory index files or malformed agent states are found, the repair engine rebuilds them automatically.

3. **Check the Web UI Status Bar:**
   - `● ACTIVE (Emerald)`: Connected to real LLM provider.
   - `● FALLBACK ACTIVE (Amber)`: Primary failed; currently running on local fallback.
   - `● SIMULATED (MOCK) (Rose)`: Network disconnected or API key missing; running in safe local simulation mode.

4. **Review Log Traces:**
   Launch Octopussy with debug logging enabled:
   ```bash
   export OCTO_LOG_LEVEL="DEBUG"
   python3 -m octopussy.cli ui
   ```

---

## 12. Release Notes v2.0.0: MCP 2026-07-28, Polyglot Tools, Skills, Harness, Teams

- **MCP 2026-07-28 only:** client and server rewritten for the stateless revision (`server/discover`, `_meta`, `MCP-Protocol-Version` and `Mcp-Method` headers, `input_required` rounds, pagination). `initialize` and `ping` get refused. Tested against the official Python SDK 2.4.1.
- **Polyglot tools:** `tool.json` plus a program in any language; examples in Python, Node.js, Bash and C.
- **ReACT agent:** sends name, description and inputSchema of every tool; new bracket-safe tool-call parser (JSON, `Action Input`, function-call syntax via `ast.literal_eval`, never `eval`).
- **Agent Skills (agentskills.io)** with progressive disclosure and **self-learning** with quarantine.
- **Agent harness:** guardrails, tool policy, approvals, secret-exfiltration check, untrusted-output wrapping.
- **Multi-agent teams:** supervisor, sequential, parallel, review, debate, blackboard, handoff (`octopussy team`).

---

## 13. Release Notes v1.1.0: Tool Permissions, Web Access & Voice Enhancements

### 13.1 Agent Tool Restriction & Permissions Panel
Octopussy v1.1.0 introduces a dedicated policy panel for fine-grained tool authorization:
- **Where to find it**: Click **`🛡️ Tools & Policy`** in the header navigation.
- **Granular Control**: Every agent tool (`web_search`, `web_fetch`, `shell`, `python_repl`, `file_write`, `wiki_search`, etc.) can be individually enabled or disabled.
- **Bulk Actions**: Use **Enable All** or **Disable All** for quick provisioning.
- **Enforcement**: Restricted tools are stripped from the active agent tool registry, guaranteeing agents cannot invoke blocked actions.
- **REST Endpoints**:
  - `GET /api/tools`: Returns list of all tools, descriptions, categories, and permission states.
  - `POST /api/tools/permissions`: Accepts `{"disabled": ["tool_a", "tool_b"]}` to restrict tools dynamically.

### 13.2 Real-time Web Search & Browsing Tools
Octopussy features first-class Internet retrieval:
- **`web_search`**: Searches live web endpoints via DuckDuckGo HTML Lite and public gateways.
- **`web_fetch`**: Fetches URLs over HTTP/HTTPS, extracting clean text from HTML while stripping markup and scripts.
- **Agent Intelligence**: The local synthesis provider and agent planning loops automatically recognize internet browsing and search requests.

### 13.3 Hands-Free Voice Subsystem Fixes
- **Continuous Speech Buffer**: Speech input is now buffered in `voiceSpeechBuffer`, ensuring live spoken text stays visible in the `#task-input` box without vanishing.
- **Natural Pause Debouncer (1.4s)**: Replaces instantaneous utterance submission with a 1.4-second natural silence debouncer, allowing smooth dictation before autonomous execution.
- **Dual Mic Controls**: Voice can be toggled from either the top header button or directly beside the input box at the bottom.
