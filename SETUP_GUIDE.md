# Octopussy Agentic AI Platform — Setup & User Guide

This guide covers a native installation, Docker, the web UI and troubleshooting. All settings are described in [CONFIGURATION_GUIDE.md](CONFIGURATION_GUIDE.md).

---

## 1. What you need

- Python 3.10, 3.11 or 3.12.
- A real LLM: a local server (Ollama, LM Studio, llama.cpp, MLX, vLLM) or a cloud account (OpenRouter, OpenAI, Anthropic, Groq, Gemini, Azure OpenAI, AWS Bedrock). There is no built-in substitute.
- Network access for cloud models, web search, Telegram, e-mail, webhooks and remote MCP servers.

---

## 2. Native installation

```bash
git clone https://github.com/ms1963/octopussy_learn.git
cd octopussy_learn
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Run all later commands in this folder with the virtual environment active.

On Windows PowerShell, replace the Linux and macOS commands of this guide as follows:

| Linux and macOS | Windows PowerShell |
|---|---|
| `python3` | `python` |
| `source .venv/bin/activate` | `.venv\Scripts\activate` |
| `cp` | `copy` |
| `export NAME="value"` | `$env:NAME="value"` |

If your system has no `python3` command, also change `python3` to `python` in the `command` list under `mcp` in your configuration file.

Then choose **either** Option A **or** Option B. Both start from a sample file that you copy and edit:

| | Option A: local | Option B: cloud |
|---|---|---|
| Runs with | Ollama | OpenRouter |
| Model | `muse-glimmer-1.5` | `openai/gpt-6-luna-pro` |
| Jev routing hints | Off | On |
| You need | 24 GB graphics card or 32 GB Mac | OpenRouter API key |
| Download | About 19 GB | None |
| Your config file | `my-ollama.json` | `my-openrouter.json` |

### Option A: local model with Ollama and muse-glimmer-1.5

Install the current version of Ollama from https://ollama.com/download and start it. Then download the model and copy the Ollama sample file:

```bash
ollama pull muse-glimmer-1.5
ollama list                          # the model must be listed
cp octopussy_ollama_nojev.json my-ollama.json
```

In `my-ollama.json`, change `model`. The `llm` block then looks like this; leave the rest of the file as it is:

```json
"llm": {
  "provider": "ollama",
  "model": "muse-glimmer-1.5",
  "base_url": "http://localhost:11434",
  "fallback_provider": null,
  "temperature": 0.7,
  "max_tokens": 2048
}
```

Optional, in the same terminal before you start Octopussy:

```bash
export OLLAMA_TIMEOUT=600     # seconds to wait for an answer (default 180)
export OLLAMA_NUM_CTX=32768   # context window in tokens (default 16384); needs more memory
```

On a machine without enough memory, use a smaller model, for example `llama3.1:8b` (the model of the sample file) or `qwen2.5:3b`. They run on a CPU and call tools, but a task can take minutes there and the answers are weaker. Ollama uses Apple Metal or an NVIDIA GPU on its own when run natively.

### Option B: OpenRouter with GPT-6-Luna-Pro and Jev

Create a key at https://openrouter.ai/keys. The model and Jev both use this key. Set it in the terminal, not in the configuration file, and copy the OpenRouter sample file with Jev:

```bash
export OPENROUTER_API_KEY="your-key"
cp octopussy_openrouter_jev.json my-openrouter.json
```

The key is set only in this terminal; set it again in a new one.

In `my-openrouter.json`, change `model` and `fallback_provider` in the `llm` block. With no fallback provider, the other `fallback_*` lines have no effect and can stay. The `jev` block is already correct:

```json
"llm": {
  "provider": "openrouter",
  "model": "openai/gpt-6-luna-pro",
  "base_url": "https://openrouter.ai/api/v1",
  "api_key": "${OPENROUTER_API_KEY}",
  "fallback_provider": null,
  "fallback_model": "llama3.1:8b",
  "fallback_base_url": "http://localhost:11434",
  "temperature": 0.7,
  "max_tokens": 2048
},
"jev": {
  "enabled": true,
  "model": "typesafe/jev-1.16",
  "api_key_env": "OPENROUTER_API_KEY",
  "timeout": 10.0
}
```

To switch to a local model when OpenRouter fails, install Ollama and the model as in Option A and set `"fallback_provider": "ollama"` and `"fallback_model": "muse-glimmer-1.5"`.

Cost: on 1 January 2027, OpenRouter listed GPT-6-Luna-Pro at $0.10 per million input tokens and $0.50 per million output tokens. Jev is billed separately.

### Check and start

The examples use `my-openrouter.json`; for Option A use `my-ollama.json`:

```bash
python3 -m octopussy.cli -c my-openrouter.json doctor
python3 -m octopussy.cli -c my-openrouter.json run "Use the calculator: 17*23"
python3 -m octopussy.cli -c my-openrouter.json ui --host 127.0.0.1
```

- `doctor` should show a line starting with `[PASS] LLM Provider`.
- `run` should answer `391`. With Jev on, the output also contains a line with `Jev routing hint`.
- The environment variables `OCTO_LLM_PROVIDER` and `OCTO_LLM_MODEL` override the file. If you set them earlier, remove them: `unset OCTO_LLM_PROVIDER OCTO_LLM_MODEL` (PowerShell: `Remove-Item Env:OCTO_LLM_PROVIDER, Env:OCTO_LLM_MODEL`).
- Without `-c`, Octopussy reads `octopussy.json` (or the file named in `OCTOPUSSY_CONFIG`).

Open **`http://localhost:8080`** and sign in with the admin key from `data/auth/admin_key.txt` (written on the first start; keep it private) or the value of `OCTOPUSSY_ADMIN_KEY`. More users: `python3 -m octopussy.cli users add <name> [--role admin]`.

The sample files allow 100,000 tokens per user and 500,000 tokens in total per month. Change `per_user_token_budget` and `global_token_budget` in the `security` block if you need more, or give one user an own limit with `python3 -m octopussy.cli budget <user> --set <tokens>`.

To answer Telegram, e-mail or inbound webhooks without the console, run `python3 -m octopussy.cli serve` (see section 9 of the configuration guide).

The shipped `octopussy.json` also lists two MCP servers. The second one (`remote-tools-service`, `http://127.0.0.1:8765/mcp`) is only reachable if you start it; otherwise you see a warning and can ignore or remove it:

```bash
export OCTOPUSSY_ADMIN_KEY="<a long random value>"
export OCTOPUSSY_MCP_TOKEN="$OCTOPUSSY_ADMIN_KEY"
python3 -m octopussy.mcp --http --port 8765 --tools-dir examples/polyglot_tools
```

Set `OCTOPUSSY_MCP_TOKEN` to the same value in the terminal that runs Octopussy.

---

## 3. Docker

The image contains the program, the bundled `skills/`, `examples/`, the `plugins/` folder, `octopussy.json` and `config.yaml`. It runs as a non-root user; runtime data is kept in the volume `/app/data`.

1. Set an admin key (otherwise one is generated in the volume, see step 4):
   ```bash
   export OCTOPUSSY_ADMIN_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
   ```
2. Choose the LLM. For OpenRouter: `export OPENROUTER_API_KEY=...`. For a local model use the Ollama container of the compose file and create `docker-compose.override.yml`:
   ```yaml
   services:
     octopussy:
       environment:
         - OCTO_LLM_PROVIDER=ollama
         - OCTO_LLM_MODEL=qwen2.5:3b
   ```
3. Start:
   ```bash
   docker compose up -d --build                      # OpenRouter or an Ollama on the host
   docker compose --profile ollama up -d --build     # with the Ollama container
   docker compose exec ollama ollama pull qwen2.5:3b
   ```
4. Open `http://localhost:8080` and sign in. A generated key is shown by `docker compose exec octopussy cat /app/data/auth/admin_key.txt`.

Notes:
- The console listens on all interfaces inside the container, but compose publishes it only on `127.0.0.1:8080`. Publish it on other interfaces only behind a TLS reverse proxy.
- Port `8088` is the inbound webhook. It starts when `OCTO_WEBHOOK_ENABLED=true` and `OCTO_WEBHOOK_SECRET` are set.
- Ollama on the host: `OLLAMA_BASE_URL=http://host.docker.internal:11434`; on Linux the host's Ollama must accept connections from the container (`OLLAMA_HOST=0.0.0.0 ollama serve`, protect port 11434 with your firewall).
- **GPU:** `docker compose -f docker-compose.yml -f docker-compose.gpu.yml --profile ollama up -d` gives the Ollama container an NVIDIA GPU (needs the NVIDIA Container Toolkit). When you pass files with `-f`, list an override file explicitly as well.
- Your own plugins: put them into `./plugins`; the folder is mounted read-only.

---

## 4. The web UI

### LLM status

The status shows the result of a real check of the configured providers:

| Status | Meaning |
|---|---|
| `ACTIVE` | The primary provider answers. |
| `FALLBACK ACTIVE` | The primary fails, the fallback answers. |
| `OFFLINE` | A provider is configured but not reachable, the key is rejected or the model is not pulled. |
| `NOT CONFIGURED` | No provider can be built (for example, no API key). |

For Azure and AWS Bedrock only the reachability of the endpoint is checked, not the key. Without a usable provider a task returns HTTP 503 with the reason.

Press `Cmd+L` / `Ctrl+L` to choose provider, model, URL and key for the current session or for the whole server.

### Jev card

Clicking the card cycles through `ENABLED`, `BYPASS` and `UNAVAILABLE`. With `ENABLED`, Jev is asked for a routing hint before the agent runs. In the other two states Jev is not called. The agent always does the work.

### Tools, MCP servers, channels

- The tool policy panel (admins) disables tools for the whole server. The setting is saved in `data/state/tool_permissions.json` and survives a restart.
- An MCP server added in the UI (admins) is connected immediately. If that fails, it is not added. Added servers are saved in `data/state/mcp_servers.json` and connected again after a restart; remove one with `POST /api/mcp/servers/delete`.
- Scheduler (**⏰ Scheduler** button): choose *Agent task*, write the **task description** (the exact instruction the agent gets), then choose *Every N seconds*, *Once at a time* (for example today 16:00) or *Every day at a time* (for example 08:00, optionally only on some weekdays). **History** on a task shows every run with its full result. Tasks are saved in `data/scheduler/tasks.json`, runs in `data/scheduler/history.jsonl`; both survive a restart. On the command line: `python3 -m octopussy.cli schedule add morning --daily 08:00 --task "Plan my day"` and `python3 -m octopussy.cli schedule history morning --full`. Details: configuration guide, section 9.
- Channels are configured with environment variables (see the configuration guide) or in the adapters panel.

### Sessions

Sessions are stored in `data/sessions` (or `OCTO_SESSIONS_DIR`). API keys are not stored; enter a session key again after a restart, or use environment variables.

### Voice

The voice button uses the speech functions of your browser (Web Speech API). It works in Chrome, Edge and Safari on `localhost` or HTTPS. Depending on the browser, the audio may be processed by the browser vendor's online service.

---

## 5. Troubleshooting

| Symptom | What to do |
|---|---|
| Exit code 2 / HTTP 503 "No usable LLM provider" | Set the API key or provider variables; run `doctor`. |
| `OFFLINE` with Ollama | Check `curl http://localhost:11434/api/tags` and that the model name matches exactly. |
| Timeouts with a local model | Raise `OLLAMA_TIMEOUT` or `OCTO_LLM_TIMEOUT` (seconds; default for Ollama: 180) or use a smaller model. |
| Ollama log shows the model process `killed` | Not enough memory: lower `OLLAMA_NUM_CTX` or use a smaller model. |
| Answer is tag text like `<tool name="calculator">...</tool>` | Such tool calls are executed since version 2.3.0. Update Octopussy. |
| Very slow answers with a reasoning model (muse-glimmer, qwen3) | Thinking is off by default (`OLLAMA_THINK=false`). Large models (30B) still need a lot of memory and time per answer on a laptop; try a smaller tag or raise `OLLAMA_TIMEOUT`. |
| A scheduled task did not run | Scheduled tasks run only while `ui` or `serve` is running. Check `python3 -m octopussy.cli schedule list` (status, next run), `schedule history <name> --full` and `scheduler.timezone`. A daily task missed while Octopussy was stopped runs at its next time. |
| `401 Unauthorized` from OpenRouter | Set `OPENROUTER_API_KEY` in the terminal that runs Octopussy. |
| MCP warning at start | Start that server, or remove it from `octopussy.json`. Only MCP revision 2026-07-28 works. |
| `web_search` error | DuckDuckGo is unreachable or blocks you; set `OCTO_SEARXNG_URL`. |
| Speech tool error | Install `espeak-ng` (output) and `faster-whisper` or `whisper` (input). |
| llama.cpp or MLX on port 8080 | That is also the UI port; start the UI with `--port 9000`. |

Diagnostics:

```bash
python3 -m octopussy.cli doctor
python3 -m octopussy.cli self-diagnose            # also repairs missing folders and files
OCTO_LOG_LEVEL=DEBUG python3 -m octopussy.cli ui
python3 -c "from octopussy.llm.factory import check_provider_status; print(check_provider_status())"
```
