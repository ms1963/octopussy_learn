# Octopussy Agentic AI Platform — Setup & User Guide

Welcome to **Octopussy**, the resilient, enterprise-grade multi-agent platform designed by Michael Stal. This guide walks you through setting up Octopussy locally or via Docker with direct GPU acceleration across Linux, Windows (WSL2), and macOS.

---

## 1. Quick Architecture Overview

Octopussy integrates:
- **POSA Blackboard Architecture:** Autonomous planner, researcher, coder, and critic agents working on a shared blackboard.
- **Dual-Process Router:**
  - **System-1 (Jev):** Optional routing hint from the Jev decision model via the OpenRouter Decisions API (`typesafe/jev-1.16`).
  - **System-2 (LLM Deliberation):** Multi-step reasoning via Ollama or OpenRouter.
- **Resilience Engineering:** Primary LLM $\to$ fallback LLM, both real providers with active connectivity checks. If both fail, Octopussy reports the error; it never simulates an answer.
- **3-Tier Context Memory:** Ephemeral session working memory, Andrey Karpathy Markdown Wiki graph, and episodic vector storage.

---

## 2. Prerequisites & LLM Setup (Ollama)

To run Octopussy with real local LLMs, install **Ollama**:
- Download: [ollama.com/download](https://ollama.com/download)
- Pull your desired model(s):
  ```bash
  # For Google Gemma (recommended):
  ollama pull gemma2:9b
  # or
  ollama pull gemma:7b

  # For Meta LLaMA:
  ollama pull llama3.1:8b
  ```
- Verify Ollama is running and responding:
  ```bash
  curl http://localhost:11434/api/tags
  ```

---

## 3. Direct GPU Acceleration Setup with Docker

Octopussy provides native containerization with GPU passthrough for all major platforms.

### A. macOS (Apple Silicon M1 / M2 / M3 / M4)
*Docker Desktop on macOS runs inside a Linux VM that cannot directly virtualize Apple Metal GPU. The recommended, highest-performance architecture is:*
1. Run **Ollama natively** on macOS (Ollama automatically utilizes 100% Metal GPU / Neural Engine).
2. Start the Octopussy container using `host.docker.internal`:
   ```bash
   docker compose up -d --build
   ```
3. Open `http://localhost:8080` in your browser. Octopussy will connect directly to your native, Metal-accelerated Ollama!

---

### B. Linux (NVIDIA GPU)
1. Ensure the **NVIDIA Container Toolkit** is installed:
   ```bash
   sudo apt-get install -y nvidia-container-toolkit
   sudo systemctl restart docker
   ```
2. Verify GPU passthrough:
   ```bash
   docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi
   ```
3. Start Octopussy with GPU-accelerated Ollama:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
   ```
4. Pull the model into the containerized Ollama:
   ```bash
   docker exec -it octopussy-ollama ollama pull gemma2:9b
   ```

---

### C. Windows 10 / 11 (NVIDIA GPU via WSL2)
1. Install Docker Desktop with the **WSL2-based engine** enabled.
2. In PowerShell or WSL2 terminal, navigate to the folder:
   ```powershell
   docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
   docker exec -it octopussy-ollama ollama pull gemma2:9b
   ```

---

## 4. Native Local Setup (Without Docker)

If you prefer running directly in Python:

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate       # On Linux/macOS
# .venv\Scripts\activate       # On Windows

# 2. Install dependencies
pip install -r requirements.txt

# 3. (Optional) Configure settings in octopussy.json
# You can select your provider ("ollama" or "openrouter") and model.

# 4. Launch the Web Interface & Server
python3 -m octopussy.ui.server
```

Open your browser at: **`http://localhost:8080`**

---

## 5. UI Features & Controls

### A. Honest LLM Connection Reporting
- In the top-left **Session LLM Configuration** card:
  - When Ollama is running and reachable: Displays **`● ACTIVE`** or **`● READY`** with your model name.
  - If no provider answers: Displays **`● OFFLINE`** (configured but unreachable) or **`● NOT CONFIGURED`**. Tasks then fail with a clear error; there is no mock engine.
  - Press `Cmd + L` (or `Ctrl + L`) to reconfigure the LLM provider, base URL, or API key at runtime.

### B. Jev System-1 Reflex Tri-State Control
Click on the **Jev Reflex Engine** card in the left sidebar to cycle between three states:
1. **`ENABLED` (Cyan):** Jev is asked for a routing hint before the agent runs (network call to the Decisions API).
2. **`BYPASS` (Amber):** System-1 bypassed; every request goes directly to the full deliberative agent path.
3. **`UNAVAILABLE` (Rose):** Jev subsystem turned off.

### C. Concurrent Sessions Toggle
- In the left sidebar under **Concurrent Sessions**:
  - Click the **Concurrent Sessions** header to collapse or expand the active workspace sessions panel.
  - Click the **`[CONCURRENT: ON]`** button to toggle between isolated multi-session concurrency and single-session lock.
  - Click **`+ New Session`** to create an independent workspace with its own conversation memory, files, and isolated agent state.

---

## 6. Troubleshooting & Diagnostics

- **Run Self-Diagnostics:**
  Click the **Diagnostics** button in the UI header or run:
  ```bash
  python3 -m octopussy.cli diagnose
  ```
- **Check Connectivity from Terminal:**
  ```bash
  python3 -c "from octopussy.llm.factory import check_provider_status; print(check_provider_status())"
  ```
