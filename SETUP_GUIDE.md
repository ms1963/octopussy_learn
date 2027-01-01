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

### Option A: local model with Ollama

```bash
# Install from https://ollama.com/download, then:
ollama pull qwen2.5:3b
curl http://localhost:11434/api/tags      # the model must be listed
export OCTO_LLM_PROVIDER=ollama
export OCTO_LLM_MODEL=qwen2.5:3b
```

`qwen2.5:3b` runs on a CPU and calls tools, but a task can take minutes there and the answers are often weak. Prefer a larger model if your hardware allows it. Ollama uses Apple Metal or an NVIDIA GPU on its own when run natively.

### Option B: cloud model

```bash
export OPENROUTER_API_KEY="sk-or-..."
export OCTO_LLM_PROVIDER=openrouter
export OCTO_LLM_MODEL=openai/gpt-5.4-mini
```

On Windows PowerShell use `$env:NAME="value"` instead of `export`.

### Check and start

```bash
python3 -m octopussy.cli doctor
python3 -m octopussy.cli run "What is 17 * 23? Use the calculator."
python3 -m octopussy.cli ui --host 127.0.0.1
```

Open **`http://localhost:8080`** and sign in with the admin key from `data/auth/admin_key.txt` (written on the first start) or the value of `OCTOPUSSY_ADMIN_KEY`. More users: `python3 -m octopussy.cli users add <name> [--role admin]`.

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
- Scheduled tasks are saved in `data/scheduler/tasks.json` and survive a restart.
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
| Timeouts with a local model | Raise `OCTO_LLM_TIMEOUT` (seconds; default for Ollama: 180) or use a smaller model. |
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
