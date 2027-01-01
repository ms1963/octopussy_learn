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
export OCTO_LLM_MODEL=openai/gpt-4o-mini
```

On Windows PowerShell use `$env:NAME="value"` instead of `export`.

### Check and start

```bash
python3 -m octopussy.cli doctor
python3 -m octopussy.cli run "What is 17 * 23? Use the calculator."
python3 -m octopussy.cli ui --host 127.0.0.1
```

Open **`http://localhost:8080`**. The web UI has no login; without `--host 127.0.0.1` it is reachable from your whole network.

The shipped `octopussy.json` also lists two MCP servers. The second one (`remote-tools-service`, `http://127.0.0.1:8765/mcp`) is only reachable if you start it; otherwise you see a warning and can ignore or remove it:

```bash
export OCTOPUSSY_ADMIN_KEY="<a long random value>"
export OCTOPUSSY_MCP_TOKEN="$OCTOPUSSY_ADMIN_KEY"
python3 -m octopussy.mcp --http --port 8765 --tools-dir examples/polyglot_tools
```

Set `OCTOPUSSY_MCP_TOKEN` to the same value in the terminal that runs Octopussy.

---

## 3. Docker

The image contains the platform code only. It does **not** contain an LLM, `octopussy.json`, the bundled `skills/` or `examples/`, so inside the container the built-in defaults apply (primary `openrouter`, fallback `ollama` with `gemma4:12b`).

Ollama is **not** part of the compose files. Run it on the host.

1. Create `docker-compose.override.yml` to choose the model:
   ```yaml
   services:
     octopussy:
       environment:
         - OCTO_LLM_PROVIDER=ollama
         - OCTO_LLM_MODEL=qwen2.5:3b
       extra_hosts:
         - "host.docker.internal:host-gateway"
   ```
   For OpenRouter you only need `export OPENROUTER_API_KEY=...` before starting.
2. Start:
   ```bash
   docker compose up -d --build
   ```
3. Open `http://localhost:8080`.

Notes:
- **Linux:** the host's Ollama must accept connections from the container, for example `OLLAMA_HOST=0.0.0.0 ollama serve`. Protect port 11434 with your firewall.
- **GPU:** `docker-compose.gpu.yml` gives the Octopussy container access to an NVIDIA GPU. Octopussy itself does not run models, so this does not speed up a host Ollama. When you pass files with `-f`, the override file must be listed explicitly.
- Port 8000 is published by the compose files, but nothing listens on it: the container starts only the web UI.
- The web UI has no login. To limit it to your own machine, change the port mapping to `"127.0.0.1:8080:8080"` in `docker-compose.yml`.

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

- The tool policy panel disables tools for the whole server until restart.
- An MCP server added in the UI is connected immediately. If that fails, it is not added. It is not written to `octopussy.json`, so it is gone after a restart.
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
