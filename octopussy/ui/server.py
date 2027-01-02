"""
Octopussy Cybernetic Glassmorphism Web Interface & Control Plane.

Provides:
- High-visibility, comfortable cybernetic scrollbars across entire UI (Sidebar, Feed, Modals)
- Top & Bottom quick-jump navigation triggers on left and right panels
- Configurable Agent Output Presentation:
  * "Sudden Instant Pop-up" (instant insertion) vs "Soft Smooth Scroll & Typing" (smooth animated stream)
- Multi-Session Context Memory (isolated working memory, turn history, and UI per session)
- Concurrent Multi-User Switching
- Per-Session LLM Customization (Command+L shortcut or LLM button to override Provider/Model)
- Task Scheduler Management (Interval, One-off, Event triggers with live history)
- Channel Adapters & Gateway Management (Telegram, Email, Webhook probing & config)
- Hands-Free Continuous Voice Assistant (STT with VAD silence auto-dispatch & TTS auto-resume)
- Real-time Multi-Agent Execution & Reasoning trace
- Live LLM Provider & Model Connection Status (Online / Offline / Auth)
- Every task runs through the guarded ReACT agent (harness, tools, MCP, skills); Jev only adds a routing hint
- Full REST endpoints
- Login with API keys (security.require_login), roles "admin"/"user" (security.enforce_rbac),
  token budgets per user, MCP servers / tool permissions persisted in <data_dir>/state
"""

import os
import json
import time
import logging
import threading
import secrets
from http.cookies import SimpleCookie
try:
    from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
except ImportError:
    from http.server import HTTPServer as ThreadingHTTPServer, SimpleHTTPRequestHandler
from typing import Dict, Any, List

from octopussy.config import get_config, set_config, OctopussyConfig
from octopussy.jev.client import JevSystem1Proxy, JevUnavailableError
from octopussy.agents.react import ReACTAgent
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.llm.factory import check_provider_status, LLMNotConfiguredError
from octopussy.llm.base import Message
from octopussy.llm.attachment import Attachment
from octopussy.memory.session import SessionManager, Session
from octopussy.scheduler.engine import TaskScheduler
from octopussy.scheduler.patterns import AutonomousSchedulerPatterns
from octopussy.channels.gateway import ChannelGateway
from octopussy.security.auth import AuthManager, User
from octopussy.security.token_budget import TokenBudgetExceededError
from octopussy import state as persisted_state

logger = logging.getLogger("octopussy.ui")

session_mgr = SessionManager.get_instance()
scheduler = TaskScheduler.get_instance()
if get_config().scheduler.enabled:
    scheduler.start()
gateway = ChannelGateway.get_instance()
# Tool permissions set in the UI survive a restart (<data_dir>/state/tool_permissions.json).
DISABLED_TOOLS = set(persisted_state.load_disabled_tools(get_config()))

# ---------------------------------------------------------------------------
# Login and roles. REQUIRE_LOGIN None = follow security.require_login
# (OCTOPUSSY_REQUIRE_LOGIN); True/False overrides it (tests, embedding).
# ---------------------------------------------------------------------------
REQUIRE_LOGIN = None
SESSION_COOKIE = "octo_session"
_AUTH = None
_AUTH_LOCK = threading.RLock()
_SECRET = None
# Without login the console is a local single-user tool: the caller acts as admin.
LOCAL_ADMIN = User(user_id="local", username="local", role="admin", api_key="")

# POST endpoints that change the whole installation: admin only when security.enforce_rbac.
ADMIN_POST_PATHS = (
    "/api/mcp/servers", "/api/mcp/servers/delete", "/api/config", "/api/scheduler",
    "/api/scheduler/run_now", "/api/scheduler/delete", "/api/scheduler/toggle", "/api/scheduler/pattern/recurring",
    "/api/scheduler/pattern/onetime", "/api/scheduler/pattern/event_email_telegram",
    "/api/scheduler/event/trigger", "/api/tools/permissions", "/api/adapters/configure",
    "/api/diagnose", "/api/auth/users",
)
ADMIN_GET_PATHS = ("/api/diagnose", "/api/auth/users")


def login_required() -> bool:
    if REQUIRE_LOGIN is not None:
        return bool(REQUIRE_LOGIN)
    return bool(get_config().security.require_login)


def get_auth() -> AuthManager:
    """User store <data_dir>/auth/users.json; the admin key comes from OCTOPUSSY_ADMIN_KEY or admin_key.txt."""
    global _AUTH
    with _AUTH_LOCK:
        if _AUTH is None:
            cfg = get_config()
            _AUTH = AuthManager(store_path=cfg.data_path("auth", "users.json"))
            if _AUTH.generated_admin_key_file:
                logger.warning("First start: admin API key written to %s", _AUTH.generated_admin_key_file)
        return _AUTH


def reset_auth() -> None:
    """Forget the loaded user store and cookie secret (the next request reloads them)."""
    global _AUTH, _SECRET
    with _AUTH_LOCK:
        _AUTH = None
        _SECRET = None


def _cookie_secret() -> str:
    """security.secret_key (OCTO_SECRET_KEY), else a random key kept in <data_dir>/auth/secret_key."""
    global _SECRET
    with _AUTH_LOCK:
        if _SECRET:
            return _SECRET
        cfg = get_config()
        if cfg.security.secret_key:
            _SECRET = cfg.security.secret_key
            return _SECRET
        path = cfg.data_path("auth", "secret_key")
        try:
            with open(path, "r", encoding="utf-8") as f:
                _SECRET = f.read().strip()
        except OSError:
            _SECRET = ""
        if len(_SECRET) < 32:
            from octopussy.security.auth import _write_private
            _SECRET = secrets.token_hex(32)
            _write_private(path, _SECRET + "\n")
        return _SECRET

# ---------------------------------------------------------------------------
# Shared agent runtime: built-in + polyglot tools, MCP servers, skills, harness.
# Built once on first use; MCP servers added in the UI are connected into it.
# ---------------------------------------------------------------------------
_RUNTIME = None
_RUNTIME_LOCK = threading.RLock()
MCP_STATUS: Dict[str, Dict[str, Any]] = {}


def _connect_mcp_server(rt, srv) -> Dict[str, Any]:
    """Connect one MCP server for real (initialize + tools/list) and import its tools."""
    from octopussy.mcp.client import client_from_config
    client = client_from_config(srv)
    try:
        client.discover()
        names = client.register_remote_tools(rt.registry, prefix=f"{srv.name}__")
    except Exception:
        try:
            client.close()
        except Exception:
            pass
        raise
    rt.mcp_clients.append(client)
    info = {"status": "connected", "tools": sorted(names), "error": None,
            "server_info": getattr(client, "server_info", {}) or {}}
    MCP_STATUS[srv.name] = info
    return info


def get_runtime():
    global _RUNTIME
    with _RUNTIME_LOCK:
        if _RUNTIME is None:
            from octopussy.runtime import build_runtime
            cfg = get_config()
            rt = build_runtime(cfg, llm=None, approver=None, connect_mcp=False, learning=False)
            for err in rt.errors:
                logger.warning(err)
            # MCP servers added in the UI earlier (<data_dir>/state/mcp_servers.json).
            persisted_state.apply_persisted_mcp_servers(cfg)
            if cfg.mcp.enabled:
                for srv in cfg.mcp.servers:
                    try:
                        _connect_mcp_server(rt, srv)
                    except Exception as e:
                        MCP_STATUS[srv.name] = {"status": "error", "tools": [], "error": str(e)}
                        logger.warning("MCP server %s: %s", srv.name, e)
            _RUNTIME = rt
        return _RUNTIME


def reset_runtime() -> None:
    """Drop the shared runtime (closes MCP connections); the next request rebuilds it."""
    global _RUNTIME
    with _RUNTIME_LOCK:
        if _RUNTIME is not None:
            _RUNTIME.close()
        _RUNTIME = None
        MCP_STATUS.clear()


def _json_reply(handler, status: int, payload: Dict[str, Any]) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.end_headers()
    handler.wfile.write(json.dumps(payload, default=str).encode("utf-8"))

HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Octopussy Agentic AI Platform - Cybernetic Glassmorphism Console</title>
  <!-- 100% Offline Native System UI Font Stack -->
  <link rel="stylesheet" href="/static/styles.css?v=3">
</head>
<body>

  <!-- Left Sidebar -->
  <div class="sidebar" id="sidebar">
    <div class="brand">
      <div class="logo">💠 Octopussy <span class="logo-badge">ENTERPRISE</span></div>
    </div>

    <!-- Quick Navigation Bar for Sidebar -->
    <div class="scroll-nav-bar">
      <span>Sidebar Controls</span>
      <span class="scroll-btn-link" onclick="scrollSidebarToBottom()" title="Jump to bottom of left menu">
        ↓ Scroll to Bottom
      </span>
    </div>

    <!-- Presentation Style Toggle: Sudden Instant Pop-Up vs Soft Typing/Smooth Scroll -->
    <div class="presentation-panel">
      <div class="presentation-header">
        <span>Display & Animation</span>
        <span class="stat-badge" id="display-mode-badge">LIVE STREAM</span>
      </div>
      <select id="presentation-select" class="presentation-select" onchange="onPresentationModeChanged()">
        <option value="soft" selected>Live Token Stream (LLM Speed)</option>
        <option value="sudden">Instant Pop-up (Wait & Show All)</option>
      </select>
    </div>

    <!-- User Switcher -->
    <div class="user-panel">
      <div class="user-header">
        <span>Active User Profile</span>
        <span style="font-size: 0.65rem; color: var(--accent-cyan); cursor: pointer;" onclick="promptNewUser()">+ NEW USER</span>
      </div>
      <select id="user-select" class="user-select" onchange="onUserChanged()">
        <option value="default_user">default_user</option>
      </select>
    </div>
    <div class="user-panel" id="login-panel" style="display:none;">
      <div class="user-header">
        <span id="login-info">Signed in</span>
        <span style="font-size: 0.65rem; color: var(--accent-cyan); cursor: pointer;" onclick="logout()">LOG OUT</span>
      </div>
    </div>

    <!-- Multi-Session Management -->
    <div class="section-title" style="display: flex; justify-content: space-between; align-items: center; cursor: pointer;" onclick="toggleConcurrentSessionsPanel()" title="Click to Toggle Concurrent Sessions Mode">
      <span>Concurrent Sessions</span>
      <span id="concurrent-sessions-toggle-btn" class="stat-badge" style="font-size: 0.68rem; padding: 2px 8px; cursor: pointer;">CONCURRENT: ON</span>
    </div>
    <div class="session-panel" id="session-panel-container">
      <div class="session-header">
        <span id="session-count-label">Active Workspaces</span>
        <div style="display: flex; gap: 6px;">
          <button class="btn-new-session" onclick="toggleConcurrentSessionsMode()" title="Toggle Single vs Concurrent Mode" id="session-mode-btn" style="background: rgba(255,255,255,0.08); font-size: 0.7rem;">Mode: Multi</button>
          <button class="btn-new-session" onclick="promptNewSession()">+ New Session</button>
        </div>
      </div>
      <div id="session-list" style="display: flex; flex-direction: column; gap: 6px;">
        <div class="session-item active" id="session-item-default" onclick="switchSession('default')">
          <div class="session-title-wrap">
            <span class="session-title-text">Main Session</span>
            <span class="session-meta-text">🌐 default ({{INITIAL_LLM_MODEL}}) • Active</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Live Toggleable Runtime Status -->
    <div id="runtime-status-pill" class="status-pill" onclick="toggleMultiAgentRuntime()" title="Click to toggle runtime state">
      <span style="display: flex; align-items: center; gap: 8px;">
        <span class="dot-pulse"></span>
        <span id="runtime-status-label">Multi-Agent Runtime: Active</span>
      </span>
      <span style="font-size: 0.7rem; opacity: 0.8;">TOGGLE</span>
    </div>

    <!-- Live Connection Status to LLM -->
    <div class="section-title">Session LLM Configuration</div>
    <div class="connection-card" id="connection-card" onclick="openLlmModal()" title="Click or Press Cmd+L to configure Session LLM">
      <div class="connection-header">
        <span id="llm-provider-name" style="color: #fff;">{{INITIAL_LLM_PROVIDER}}</span>
        <span id="llm-status-badge" class="status-indicator connected">● READY</span>
      </div>
      <div style="font-size: 0.78rem; color: var(--accent-cyan); font-family: ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Monaco, Consolas, monospace;" id="llm-model-name">{{INITIAL_LLM_MODEL}}</div>
      <div style="font-size: 0.72rem; color: var(--text-muted); display: flex; justify-content: space-between; align-items: center;">
        <span id="llm-mode-badge">Configured LLM Engine</span>
        <span class="kbd-shortcut">Cmd+L</span>
      </div>
    </div>

    <!-- Reflex & Jev Control -->
    <div class="section-title">Decision Architecture (Click to Toggle)</div>
    <div class="card" id="jev-card" onclick="toggleJev()">
      <b>Jev Reflex Engine <span class="stat-badge" id="jev-badge">ENABLED</span></b>
      <div>• Mode: <span id="jev-mode-label">System-1 (&lt;0.15ms Reflex)</span></div>
      <div>• Calibrated Temperature Softmax</div>
      <div>• Fast Path: Direct Reflex Execution</div>
    </div>

    <!-- Knowledge Base Quick Query -->
    <div class="section-title">Knowledge Architecture</div>
    <div class="card" onclick="quickTask('wiki search index')">
      <b>Andrey Karpathy Wiki <span class="stat-badge">LLM Wiki</span></b>
      <div>• Dynamic Markdown Knowledge Graph</div>
      <div>• Click to inspect graph index</div>
      <div>• Target: <code>data/wiki/INDEX.md</code></div>
    </div>

    <!-- Task Scheduler Card -->
    <div class="section-title">Task Scheduler & Daemon</div>
    <div class="card" onclick="openSchedulerModal()">
      <b>Autonomous Scheduler <span class="stat-badge" id="scheduler-badge">Active</span></b>
      <div>• Every N seconds, once at a time, daily at a time</div>
      <div>• Run history with full results</div>
      <div>• Click to manage scheduled tasks</div>
    </div>

    <!-- Protocols & Adapters Card -->
    <div class="section-title">Protocols & Adapters</div>
    <div class="card" onclick="openAdaptersModal()">
      <b>Channel Adapters <span class="stat-badge" id="adapters-badge">3 Registered</span></b>
      <div>• Telegram, Email & Universal Webhook</div>
      <div>• 20 Built-in Model Context Protocol tools</div>
      <div>• Click to configure & probe adapters</div>
    </div>

    <!-- Bottom Scroll-to-Top Anchor -->
    <div style="padding: 12px 0 6px 0; text-align: center;" id="sidebar-bottom">
      <span class="scroll-btn-link" onclick="scrollSidebarToTop()">↑ Back to Top of Sidebar</span>
    </div>
  </div>

  <!-- Main Console -->
  <div class="main">
    <div class="header">
      <div class="header-info">
        <div class="header-title-row">
          <h2>Interactive Agent Console</h2>
          <span id="current-session-badge" class="session-badge">Session: default</span>
        </div>
        <p id="header-subtitle">Real-time autonomous execution with isolated context memory per session.</p>
      </div>
      <div class="btn-group">
        <button class="action-btn" id="voice-btn" onclick="toggleHandsFreeVoice()" title="Toggle Hands-Free Voice Assistant (STT & TTS)">
          <span id="voice-icon">🎙️</span> <span id="voice-label">Voice: OFF</span>
        </button>
        <button class="action-btn" onclick="openSchedulerModal()" title="Open Task Scheduler">
          <span>⏰ Scheduler</span>
        </button>
        <button class="action-btn" onclick="openAdaptersModal()" title="Configure Adapters">
          <span>🔌 Adapters</span>
        </button>
        <button class="action-btn" id="tools-panel-btn" onclick="openToolsModal()" title="Manage Agent Tool Permissions">
          <span>🛡️ Tools & Policy</span>
        </button>
        <button class="action-btn" onclick="openLlmModal()" title="Configure LLM for this session (Cmd+L)">
          <span>⚙️ LLM</span> <span class="kbd-shortcut">⌘L</span>
        </button>
        <button class="action-btn" onclick="clearFeed()">Clear Feed</button>
        <button class="action-btn primary" onclick="runDiagnostics()">Doctor Self-Diagnosis</button>
      </div>
    </div>

    <!-- Feed Container with high-contrast visible scrollbar -->
    <div class="feed" id="feed">
      <div class="bubble response bubble-soft">
        <div class="meta-tag emerald">OCTOPUSSY READY</div><br>
        Autonomous agentic runtime initialized. Enter any natural language instruction (e.g. <i>"Write a short essay on POSA patterns"</i> or <i>"wiki search architecture"</i>), or toggle display mode and voice above.
      </div>
    </div>

    <!-- Quick Feed Scroll to Bottom Button -->
    <div class="feed-scroll-btn" onclick="scrollFeedToBottom()" title="Scroll feed to bottom">↓</div>

    <!-- Attachments Preview Bar -->
    <div id="attachment-preview-bar" style="display:none; padding: 6px 12px; background: rgba(0,0,0,0.25); border-top: 1px solid var(--border-color); font-size: 0.75rem; color: var(--accent-cyan); display: none; align-items: center; gap: 8px; flex-wrap: wrap;">
      <span style="font-weight: 600; color: var(--text-muted);">Attachments:</span>
      <div id="attachment-chips" style="display: flex; gap: 6px; flex-wrap: wrap;"></div>
    </div>

    <!-- Input Footer with prominent Voice Mic Toggle Button -->
    <div class="input-box">
      <input type="file" id="file-attachment-input" style="display:none;" multiple onchange="onFilesSelected(event)">
      <button class="action-btn" id="attach-btn" title="Add Attachment (Text, Image, Audio, Video)" onclick="document.getElementById('file-attachment-input').click()" style="padding: 6px 10px; font-size: 0.85rem; margin-right: 4px;">📎</button>
      <button class="action-btn voice-mic-btn" id="input-voice-btn" onclick="toggleHandsFreeVoice()" title="Turn Voice Mode ON/OFF (Click to speak)">
        <span id="input-voice-icon">🎙️</span> <span id="input-voice-label" style="font-size:0.78rem; font-weight:600; margin-left:3px;">Voice: OFF</span>
      </button>
      <input type="text" id="task-input" class="input-field" placeholder="Instruct Octopussy agent... (or click Voice to speak)" onkeydown="if(event.key==='Enter') executeTask();">
      <button class="send-btn" id="send-btn" onclick="executeTask()">Execute</button>
    </div>
  </div>

    <!-- Command L Modal (LLM Dual Configurator: Primary + Fallback) -->
  <div class="modal-backdrop" id="llm-modal" style="display: none !important; pointer-events: none !important;">
    <div class="modal-box" style="width: 580px; max-width: 95vw; max-height: 90vh; overflow-y: auto;">
      <div class="modal-title">
        <span>⚡ LLM Configurator (Primary & Fallback)</span>
        <span style="font-size: 0.8rem; cursor: pointer; color: var(--text-muted);" onclick="closeLlmModal()">✕</span>
      </div>
      <p style="font-size: 0.78rem; color: var(--text-muted); margin-top: 2px; margin-bottom: 12px;">
        Configure Primary and Fallback LLM across all 13 supported providers. Use shortcut <code>Cmd+L</code> / <code>Ctrl+L</code> anytime.
      </p>

      <!-- Scope Selector -->
      <div class="modal-field">
        <label>Configuration Scope</label>
        <select id="modal-llm-scope">
          <option value="session">Active Session Only</option>
          <option value="global">Global System Default (Runtime & Next Sessions)</option>
        </select>
      </div>

      <!-- Primary LLM Section -->
      <div style="background: rgba(0, 240, 255, 0.04); border: 1px solid rgba(0, 240, 255, 0.2); border-radius: 8px; padding: 12px; margin-top: 10px; display: flex; flex-direction: column; gap: 10px;">
        <div style="font-size: 0.82rem; font-weight: 600; color: var(--neon-cyan); display: flex; justify-content: space-between; align-items: center;">
          <span>1. PRIMARY LLM PROVIDER</span>
          <span style="font-size: 0.7rem; color: var(--text-muted);">Main Reasoning Engine</span>
        </div>
        
        <div class="modal-field">
          <label>Provider</label>
          <select id="modal-provider" onchange="onModalProviderChanged()">
            <optgroup label="Cloud & APIs">
              <option value="openrouter" selected>OpenRouter (200+ models gateway)</option>
              <option value="openai">OpenAI (GPT-4o, o1, o3)</option>
              <option value="anthropic">Anthropic (Claude 3.5 Sonnet / Haiku)</option>
              <option value="groq">Groq (Ultra-fast LPU inference)</option>
              <option value="gemini">Google Gemini (Gemini 1.5/2.0 Pro/Flash)</option>
            </optgroup>
            <optgroup label="Local Privacy Inference">
              <option value="ollama">Ollama (Default: localhost:11434)</option>
              <option value="lmstudio">LM Studio (Default: localhost:1234)</option>
              <option value="llamacpp">llama.cpp server (Default: localhost:8080)</option>
              <option value="mlx">MLX Apple Silicon (Default: localhost:8080)</option>
            </optgroup>
            <optgroup label="Enterprise & Custom Gateways">
              <option value="generic_openai">Generic OpenAI (Custom base_url)</option>
              <option value="generic_anthropic">Generic Anthropic (Custom base_url)</option>
              <option value="azure">Microsoft Azure OpenAI Service</option>
              <option value="aws">Amazon AWS Bedrock / Gateway</option>
            </optgroup>
          </select>
        </div>

        <div class="modal-field">
          <label>Model Identifier</label>
          <input type="text" id="modal-model" placeholder="e.g. openai/gpt-5.4-mini, anthropic/claude-sonnet-5.6">
        </div>

        <div class="modal-field" id="modal-api-key-field">
          <label>API Key (Optional override / env fallback)</label>
          <input type="password" id="modal-api-key" placeholder="Bearer API Key or leave empty for default">
        </div>

        <div class="modal-field" id="modal-base-url-field">
          <label>Base URL (Optional)</label>
          <input type="text" id="modal-base-url" placeholder="e.g. https://openrouter.ai/api/v1">
        </div>
      </div>

      <!-- Fallback LLM Section -->
      <div style="background: rgba(255, 170, 0, 0.04); border: 1px solid rgba(255, 170, 0, 0.2); border-radius: 8px; padding: 12px; margin-top: 10px; display: flex; flex-direction: column; gap: 10px;">
        <div style="font-size: 0.82rem; font-weight: 600; color: #ffaa00; display: flex; justify-content: space-between; align-items: center;">
          <span>2. FALLBACK LLM PROVIDER</span>
          <span style="font-size: 0.7rem; color: var(--text-muted);">Circuit-Breaker Failover</span>
        </div>

        <div class="modal-field">
          <label>Fallback Provider</label>
          <select id="modal-fallback-provider" onchange="onModalFallbackProviderChanged()">
            <optgroup label="Local Privacy Inference (Recommended for Fallback)">
              <option value="ollama" selected>Ollama (Default: localhost:11434)</option>
              <option value="lmstudio">LM Studio (Default: localhost:1234)</option>
              <option value="llamacpp">llama.cpp server (Default: localhost:8080)</option>
              <option value="mlx">MLX Apple Silicon (Default: localhost:8080)</option>
            </optgroup>
            <optgroup label="Cloud & APIs">
              <option value="openrouter">OpenRouter (200+ models gateway)</option>
              <option value="openai">OpenAI (GPT-4o, o1, o3)</option>
              <option value="anthropic">Anthropic (Claude 3.5 Sonnet / Haiku)</option>
              <option value="groq">Groq (Ultra-fast LPU inference)</option>
              <option value="gemini">Google Gemini (Gemini 1.5/2.0 Pro/Flash)</option>
            </optgroup>
            <optgroup label="Enterprise & Custom Gateways">
              <option value="generic_openai">Generic OpenAI (Custom base_url)</option>
              <option value="generic_anthropic">Generic Anthropic (Custom base_url)</option>
              <option value="azure">Microsoft Azure OpenAI Service</option>
              <option value="aws">Amazon AWS Bedrock / Gateway</option>
            </optgroup>
          </select>
        </div>

        <div class="modal-field">
          <label>Fallback Model Identifier</label>
          <input type="text" id="modal-fallback-model" placeholder="e.g. gemma4:12b, llama3.1:8b">
        </div>

        <div class="modal-field">
          <label>Fallback Base URL (Optional)</label>
          <input type="text" id="modal-fallback-base-url" placeholder="e.g. http://localhost:11434">
        </div>
      </div>

      <div class="modal-actions" style="margin-top: 14px;">
        <button class="action-btn" onclick="closeLlmModal()">Cancel</button>
        <button class="action-btn primary" onclick="saveSessionLlm()">Save & Apply Configuration</button>
      </div>
    </div>
  </div>

  <!-- Task Scheduler Modal -->
  <div class="modal-backdrop" id="scheduler-modal" style="display: none !important; pointer-events: none !important;">
    <div class="modal-box" style="width: 620px;">
      <div class="modal-title">
        <span>⏰ Autonomous Task Scheduler</span>
        <span style="font-size: 0.8rem; cursor: pointer; color: var(--text-muted);" onclick="closeSchedulerModal()">✕</span>
      </div>
      <p style="font-size: 0.78rem; color: var(--text-muted);">
        Run an agent task, a health audit or a wiki reindex every N seconds, once at a given time, or every day at a given time.
        Results of every run are kept: press "History" on a task.
      </p>

      <div style="background: rgba(255,255,255,0.03); border: 1px solid var(--border); border-radius: 8px; padding: 12px; display: flex; flex-direction: column; gap: 10px;">
        <b>New Scheduled Task</b>
        <div style="display: flex; gap: 10px;">
          <input type="text" id="sched-name" class="input-field" style="padding: 8px 10px; font-size: 0.8rem;" placeholder="Task name (e.g. Morning news)">
          <select id="sched-type" class="presentation-select" style="padding: 8px 10px; font-size: 0.8rem;" onchange="updateSchedulerForm()">
            <option value="agent_task">Agent task (your instruction)</option>
            <option value="system_diagnosis">System Diagnosis & Repair</option>
            <option value="wiki_index">Wiki Graph Reindex</option>
          </select>
        </div>
        <div id="sched-desc-row" style="display: flex; flex-direction: column; gap: 4px;">
          <label for="sched-desc" style="font-size: 0.75rem; color: var(--text-muted);">Task description: the exact instruction the agent gets at each run</label>
          <textarea id="sched-desc" class="input-field" rows="3" style="padding: 8px 10px; font-size: 0.8rem; resize: vertical;" placeholder="e.g. Summarize the three most important Agentic AI news of today in five bullet points."></textarea>
        </div>
        <div style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap;">
          <label for="sched-kind" style="font-size: 0.75rem; color: var(--text-muted);">When:</label>
          <select id="sched-kind" class="presentation-select" style="padding: 6px 10px; font-size: 0.8rem;" onchange="updateSchedulerForm()">
            <option value="interval">Every N seconds</option>
            <option value="once">Once at a time</option>
            <option value="daily">Every day at a time</option>
          </select>
          <span id="sched-interval-box"><input type="number" id="sched-interval" class="input-field" min="1" style="width: 100px; padding: 6px 10px; font-size: 0.8rem;" value="3600"> <span style="font-size: 0.75rem; color: var(--text-muted);">seconds</span></span>
          <span id="sched-once-box" style="display:none;"><input type="datetime-local" id="sched-at" class="input-field" style="padding: 6px 10px; font-size: 0.8rem;"></span>
          <span id="sched-daily-box" style="display:none;"><input type="time" id="sched-time" class="input-field" style="padding: 6px 10px; font-size: 0.8rem;" value="08:00"></span>
        </div>
        <div id="sched-days-box" style="display:none; gap: 8px; font-size: 0.75rem; color: var(--text-muted); flex-wrap: wrap;">
          Only on (none checked = every day):
          <label><input type="checkbox" class="sched-day" value="0"> Mon</label>
          <label><input type="checkbox" class="sched-day" value="1"> Tue</label>
          <label><input type="checkbox" class="sched-day" value="2"> Wed</label>
          <label><input type="checkbox" class="sched-day" value="3"> Thu</label>
          <label><input type="checkbox" class="sched-day" value="4"> Fri</label>
          <label><input type="checkbox" class="sched-day" value="5"> Sat</label>
          <label><input type="checkbox" class="sched-day" value="6"> Sun</label>
        </div>
        <div style="display: flex; gap: 10px; align-items: center;">
          <span id="sched-error" style="font-size: 0.75rem; color: var(--accent-amber);"></span>
          <button class="action-btn primary" onclick="createScheduledTask()" style="margin-left: auto;">+ Add Task</button>
        </div>
      </div>

      <div class="section-title">Scheduled Tasks</div>
      <div id="scheduler-task-list" style="display: flex; flex-direction: column; gap: 8px; max-height: 240px; overflow-y: auto;">
        <!-- Injected tasks -->
      </div>

      <div id="sched-history-box" style="display:none; flex-direction: column; gap: 6px;">
        <div class="section-title" style="display:flex; justify-content: space-between;">
          <span id="sched-history-title">Run history</span>
          <span style="cursor:pointer; color: var(--text-muted);" onclick="closeTaskHistory()">✕</span>
        </div>
        <div id="sched-history-list" style="display: flex; flex-direction: column; gap: 6px; max-height: 300px; overflow-y: auto;"></div>
      </div>

      <div class="modal-actions">
        <button class="action-btn" onclick="closeSchedulerModal()">Close</button>
      </div>
    </div>
  </div>

  
  <!-- Agent Tools & Permission Restriction Modal -->
  <div class="modal-backdrop" id="tools-modal" style="display: none !important; pointer-events: none !important;">
    <div class="modal-box" style="width: 700px; display: flex; flex-direction: column; max-height: 85vh;">
      <div class="modal-title" style="margin-bottom: 6px;">
        <span>🛡️ Agent Tool Permissions & Access Control</span>
        <span style="font-size: 0.8rem; cursor: pointer; color: var(--text-muted);" onclick="closeToolsModal()">✕</span>
      </div>
      <p style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 10px;">
        Prevent autonomous agents from invoking sensitive tools (e.g., network access, shell commands, or file mutations). Disabled tools cannot be called by any agent or reflex engine.
      </p>

      <!-- Access Control & Navigation Toolbar -->
      <div class="tools-permissions-toolbar" style="display: flex; align-items: center; justify-content: space-between; gap: 8px; background: rgba(15, 23, 42, 0.85); border: 1px solid rgba(56, 189, 248, 0.25); border-radius: 8px; padding: 8px 12px; margin-bottom: 12px; flex-wrap: wrap;">
        <!-- Action Buttons -->
        <div style="display: flex; align-items: center; gap: 6px;">
          <button class="action-btn" onclick="setAllTools(true)" style="font-size:0.75rem; padding: 4px 10px; display: flex; align-items: center; gap: 4px;" title="Enable all tools">
            <span>✅</span> Enable All
          </button>
          <button class="action-btn" onclick="setAllTools(false)" style="font-size:0.75rem; padding: 4px 10px; display: flex; align-items: center; gap: 4px;" title="Disable all tools">
            <span>🚫</span> Disable All
          </button>
          <!-- Quick Search Filter -->
          <div style="position: relative; display: flex; align-items: center; margin-left: 4px;">
            <input type="text" id="tool-search-input" placeholder="Filter tools..." oninput="filterToolsList(this.value)" style="background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.15); border-radius: 5px; color: #fff; font-size: 0.74rem; padding: 4px 8px; width: 140px; outline: none;">
          </div>
        </div>

        <!-- Scroll & Navigation Jump Controls -->
        <div style="display: flex; align-items: center; gap: 6px;">
          <span style="font-size: 0.72rem; color: var(--text-muted); margin-right: 2px;">Scroll:</span>
          <button class="action-btn" id="btn-scroll-top-tools" onclick="scrollToolsList('top')" style="font-size:0.72rem; padding: 4px 8px; display: flex; align-items: center; gap: 3px;" title="Scroll to Top of Tool List">
            <span>⬆</span> Top
          </button>
          <button class="action-btn" id="btn-scroll-up-tools" onclick="scrollToolsList('up')" style="font-size:0.72rem; padding: 4px 8px; display: flex; align-items: center; gap: 3px;" title="Scroll Up">
            <span>▲</span> Up
          </button>
          <button class="action-btn" id="btn-scroll-down-tools" onclick="scrollToolsList('down')" style="font-size:0.72rem; padding: 4px 8px; display: flex; align-items: center; gap: 3px;" title="Scroll Down">
            <span>▼</span> Down
          </button>
          <button class="action-btn" id="btn-scroll-bottom-tools" onclick="scrollToolsList('bottom')" style="font-size:0.72rem; padding: 4px 8px; display: flex; align-items: center; gap: 3px;" title="Scroll to Bottom of Tool List">
            <span>⬇</span> Bottom
          </button>
        </div>
      </div>

      <!-- Live status & tools counter badge -->
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; padding: 0 4px;">
        <span id="tools-counter-badge" style="font-size: 0.72rem; color: var(--text-muted); font-family: monospace;"></span>
        <span id="tools-status-msg" style="font-size: 0.75rem; color: var(--accent-cyan); font-weight: 500;"></span>
      </div>

      <!-- Scrollable Tools List Container -->
      <div id="tools-list" style="display: flex; flex-direction: column; gap: 8px; max-height: 380px; min-height: 200px; overflow-y: scroll; scroll-behavior: smooth; padding-right: 6px; border: 1px solid rgba(255,255,255,0.06); border-radius: 6px; padding: 8px; background: rgba(0,0,0,0.15);">
        <!-- Injected tool toggles -->
      </div>

      <div class="modal-actions" style="margin-top: 14px; display: flex; justify-content: space-between; align-items: center;">
        <div style="font-size: 0.72rem; color: var(--text-muted);">
          Policy takes effect immediately upon saving.
        </div>
        <div style="display: flex; gap: 8px;">
          <button class="action-btn" onclick="closeToolsModal()">Close</button>
          <button class="action-btn primary" onclick="saveToolPermissions()">Save Permissions</button>
        </div>
      </div>
    </div>
  </div>

  <!-- Adapters Modal -->
  <div class="modal-backdrop" id="adapters-modal" style="display: none !important; pointer-events: none !important;">
    <div class="modal-box" style="width: 620px;">
      <div class="modal-title">
        <span>🔌 External Channel & Gateway Adapters</span>
        <span style="font-size: 0.8rem; cursor: pointer; color: var(--text-muted);" onclick="closeAdaptersModal()">✕</span>
      </div>
      <p style="font-size: 0.78rem; color: var(--text-muted);">
        Configure external transport bridges (Telegram, SMTP/IMAP Email, REST Webhook) and inspect real-time connection health.
      </p>

      <div id="adapters-list" style="display: flex; flex-direction: column; gap: 10px; max-height: 320px; overflow-y: scroll;">
        <!-- Injected adapters -->
      </div>

      <div class="modal-actions">
        <button class="action-btn" onclick="closeAdaptersModal()">Close</button>
      </div>
    </div>
  </div>

  <script src="/static/app.js?v=6"></script>
</body>
</html>
"""


LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Octopussy - Login</title>
<style>
  body { margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center;
         background:#0b1020; color:#e6e9f5; font-family: system-ui, -apple-system, Segoe UI, sans-serif; }
  .card { width:360px; padding:32px; border-radius:16px; background:rgba(255,255,255,0.06);
          border:1px solid rgba(255,255,255,0.12); }
  h1 { margin:0 0 8px; font-size:22px; }
  p { margin:0 0 20px; color:#aab1cc; font-size:14px; line-height:1.4; }
  input { width:100%; box-sizing:border-box; padding:10px 12px; border-radius:8px; border:1px solid #3a4160;
          background:#121831; color:#e6e9f5; font-size:14px; }
  button { margin-top:16px; width:100%; padding:10px; border:0; border-radius:8px; background:#5b7cfa;
           color:#fff; font-size:15px; cursor:pointer; }
  #err { margin-top:12px; color:#ff7b7b; font-size:13px; min-height:16px; }
</style>
</head>
<body>
  <form class="card" id="loginForm">
    <h1>Octopussy</h1>
    <p>Sign in with your API key. The first admin key is in <code>&lt;data_dir&gt;/auth/admin_key.txt</code>
       or in OCTOPUSSY_ADMIN_KEY.</p>
    <input id="apiKey" type="password" autocomplete="current-password" placeholder="API key" required>
    <button type="submit">Sign in</button>
    <div id="err"></div>
  </form>
<script>
document.getElementById('loginForm').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const res = await fetch('/api/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                          body: JSON.stringify({api_key: document.getElementById('apiKey').value})});
  if (res.ok) { window.location.href = '/'; return; }
  let msg = 'Login failed';
  try { msg = (await res.json()).error || msg; } catch (e) {}
  document.getElementById('err').textContent = msg;
});
</script>
</body>
</html>
"""

class OctopussyHandler(SimpleHTTPRequestHandler):
    def address_string(self):
        """Avoid slow socket.getfqdn() reverse DNS lookups on corporate / VPN networks."""
        return self.client_address[0]

    # ------------------------------------------------------------------
    # Authentication and roles
    # ------------------------------------------------------------------
    def current_user(self):
        """The signed-in user: API key (Authorization: Bearer / X-API-Key) or login cookie."""
        if not login_required():
            return LOCAL_ADMIN
        cached = getattr(self, "_auth_user", None)
        if cached is not None:
            return cached
        headers = getattr(self, "headers", None) or {}
        auth = get_auth()
        user = None
        bearer = headers.get("Authorization", "") or ""
        key = bearer[7:].strip() if bearer.lower().startswith("bearer ") else (headers.get("X-API-Key") or "").strip()
        if key:
            user = auth.authenticate(key)
        if user is None:
            raw_cookie = headers.get("Cookie")
            if raw_cookie:
                jar = SimpleCookie()
                try:
                    jar.load(raw_cookie)
                except Exception:
                    jar = SimpleCookie()
                if SESSION_COOKIE in jar:
                    user = auth.verify_token(jar[SESSION_COOKIE].value, _cookie_secret())
        self._auth_user = user
        return user

    def is_admin(self, user) -> bool:
        if user is None:
            return False
        return user.role == "admin" or not get_config().security.enforce_rbac

    def _session_owner_ok(self, user, sess) -> bool:
        """Users see only their own sessions; admins see all."""
        return self.is_admin(user) or sess is None or sess.user_id == user.username

    def _effective_user_id(self, user, requested):
        """With login, a user always acts as himself; admins and the local console may pick any id."""
        if login_required() and not self.is_admin(user):
            return user.username
        if requested:
            return requested
        return user.username if login_required() else "default_user"

    def _deny(self, status: int, message: str) -> None:
        _json_reply(self, status, {"error": message})

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length).decode("utf-8") if length > 0 else ""
        return json.loads(raw) if raw else {}

    def _handle_login(self) -> None:
        try:
            data = self._read_json_body()
        except ValueError:
            self._deny(400, "Invalid JSON")
            return
        if not login_required():
            _json_reply(self, 200, {"status": "ok", "user": "local", "role": "admin", "login_required": False})
            return
        user = get_auth().authenticate(str(data.get("api_key", "")).strip())
        if user is None:
            logger.warning("Failed login from %s", self.client_address[0] if self.client_address else "?")
            self._deny(401, "Invalid or inactive API key")
            return
        hours = float(get_config().security.session_hours or 12.0)
        token = get_auth().issue_token(user, _cookie_secret(), hours * 3600.0)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", f"{SESSION_COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; "
                                       f"Max-Age={int(hours * 3600)}")
        self.end_headers()
        self.wfile.write(json.dumps({"status": "ok", "user": user.username, "role": user.role}).encode("utf-8"))

    def _handle_logout(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", f"{SESSION_COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0")
        self.end_headers()
        self.wfile.write(json.dumps({"status": "ok"}).encode("utf-8"))

    def _send_login_page(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate, max-age=0")
        self.end_headers()
        self.wfile.write(LOGIN_HTML.encode("utf-8"))

    def do_GET(self):
        self._auth_user = None
        clean_path = self.path.split("?")[0]
        if clean_path.startswith("/static/") or clean_path == "/health":
            return self._route_get()
        if clean_path == "/login":
            return self._send_login_page()
        user = self.current_user()
        if user is None:
            if clean_path in ("/", "/index.html"):
                return self._send_login_page()
            return self._deny(401, "Login required")
        if clean_path in ADMIN_GET_PATHS and not self.is_admin(user):
            return self._deny(403, "Admin role required")
        if clean_path == "/api/me":
            return _json_reply(self, 200, {"user": user.username, "role": user.role,
                                           "login_required": login_required(),
                                           "admin": self.is_admin(user)})
        if clean_path == "/api/budget":
            return self._handle_budget_get(user)
        if clean_path == "/api/auth/users":
            return _json_reply(self, 200, {"users": get_auth().list_users()})
        return self._route_get()

    def do_POST(self):
        self._auth_user = None
        clean_path = self.path.split("?")[0]
        if clean_path == "/api/login":
            return self._handle_login()
        if clean_path == "/api/logout":
            return self._handle_logout()
        user = self.current_user()
        if user is None:
            return self._deny(401, "Login required")
        if clean_path in ADMIN_POST_PATHS and not self.is_admin(user):
            return self._deny(403, "Admin role required")
        if clean_path == "/api/auth/users":
            return self._handle_users_admin()
        if clean_path == "/api/mcp/servers/delete":
            return self._handle_mcp_delete()
        return self._route_post()

    def _handle_budget_get(self, user) -> None:
        from octopussy.llm.budgeted import get_budget_manager
        cfg = get_config()
        mgr = get_budget_manager(cfg)
        me = user.username
        payload = {
            "user": me,
            "period": cfg.security.budget_period,
            "per_user_budget": mgr.limit_for(me),
            "default_user_budget": cfg.security.per_user_token_budget,
            "global_budget": cfg.security.global_token_budget,
            "used": mgr.get_user_usage(me),
            "remaining": mgr.remaining(me),
        }
        if self.is_admin(user):
            payload["stats"] = mgr.get_stats()
        _json_reply(self, 200, payload)

    def _handle_users_admin(self) -> None:
        """POST /api/auth/users {action: create|deactivate|activate|rotate, username, role}."""
        try:
            data = self._read_json_body()
        except ValueError:
            return self._deny(400, "Invalid JSON")
        auth = get_auth()
        action = str(data.get("action", "create")).lower()
        username = str(data.get("username", "")).strip()
        if not username:
            return self._deny(400, "username is required")
        try:
            if action == "create":
                role = str(data.get("role", "user"))
                if role not in ("user", "admin"):
                    return self._deny(400, "role must be 'user' or 'admin'")
                new_user = auth.register(username, role=role)
                # The key is shown exactly once; only its digest is stored.
                return _json_reply(self, 200, {"status": "ok", "username": new_user.username,
                                               "role": new_user.role, "api_key": new_user.api_key})
            if action == "rotate":
                return _json_reply(self, 200, {"status": "ok", "username": username,
                                               "api_key": auth.rotate_key(username)})
            if action in ("deactivate", "activate"):
                if action == "deactivate" and username == "admin":
                    return self._deny(400, "The admin account cannot be deactivated")
                ok = auth.deactivate(username) if action == "deactivate" else auth.activate(username)
                if not ok:
                    return self._deny(404, f"Unknown user '{username}'")
                return _json_reply(self, 200, {"status": "ok", "username": username, "action": action})
        except (KeyError, ValueError) as e:
            return self._deny(400, str(e))
        return self._deny(400, f"Unknown action '{action}'")

    def _handle_mcp_delete(self) -> None:
        try:
            data = self._read_json_body()
        except ValueError:
            return self._deny(400, "Invalid JSON")
        name = str(data.get("name", "")).strip()
        cfg = get_config()
        removed_file = persisted_state.remove_mcp_server(cfg, name)
        before = len(cfg.mcp.servers)
        cfg.mcp.servers[:] = [s_ for s_ in cfg.mcp.servers if s_.name != name]
        if not removed_file and before == len(cfg.mcp.servers):
            return self._deny(404, f"Unknown MCP server '{name}'")
        reset_runtime()          # reconnect the remaining servers on the next request
        _json_reply(self, 200, {"status": "ok", "deleted": name})

    def _route_get(self):
        clean_path = self.path.split("?")[0]
        if clean_path.startswith("/static/"):
            asset_name = clean_path[len("/static/"):].lstrip("/")
            static_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "static"))
            file_path = os.path.abspath(os.path.join(static_dir, asset_name))
            if file_path.startswith(static_dir) and os.path.exists(file_path) and os.path.isfile(file_path):
                content_type = "application/javascript; charset=utf-8" if file_path.endswith(".js") else ("text/css; charset=utf-8" if file_path.endswith(".css") else "application/octet-stream")
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate, max-age=0")
                self.send_header("Pragma", "no-cache")
                self.send_header("Expires", "0")
                self.end_headers()
                with open(file_path, "rb") as af:
                    self.wfile.write(af.read())
                return
            else:
                self.send_response(404)
                self.end_headers()
                return

        if self.path in ("/", "/index.html"):
            cfg = get_config()
            prov = (cfg.llm.provider or "NOT CONFIGURED").upper()
            mod = cfg.llm.model or "no model configured"
            html = HTML_CONTENT.replace("{{INITIAL_LLM_PROVIDER}}", f"Provider: {prov}")
            html = html.replace("{{INITIAL_LLM_MODEL}}", mod)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
        elif self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "healthy", "service": "octopussy"}).encode("utf-8"))
        elif self.path == "/api/llm/providers":
            from octopussy.llm.configurator import LLMConfigurator
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"providers": LLMConfigurator.list_providers()}).encode("utf-8"))
        elif self.path == "/api/status":
            status = check_provider_status()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(status).encode("utf-8"))
        elif self.path == "/api/diagnose":
            report = SelfDiagnosisEngine.diagnose_and_repair(auto_repair=True)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(report).encode("utf-8"))
        elif self.path.startswith("/api/users"):
            users = session_mgr.list_users()
            me = self.current_user()
            if not self.is_admin(me):
                users = [me.username]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"users": users}).encode("utf-8"))
        elif self.path.startswith("/api/scheduler/history"):
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(self.path).query)
            try:
                limit = int((q.get("limit") or ["50"])[0])
            except ValueError:
                limit = 50
            runs = scheduler.history((q.get("task_id") or [None])[0], limit=limit)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"history": runs}, default=str).encode("utf-8"))
        elif self.path.startswith("/api/scheduler"):
            tasks = scheduler.list_tasks()
            # newest first, result shortened; full text via /api/scheduler/history
            history = [dict(r, result=(r.get("result") or "")[:500] or None) for r in scheduler.history(limit=50)]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"tasks": tasks, "history": history}).encode("utf-8"))
        elif self.path.startswith("/api/mcp/servers"):
            cfg = get_config()
            get_runtime()
            servers_info = []
            for srv in cfg.mcp.servers:
                st = MCP_STATUS.get(srv.name, {"status": "disabled" if not cfg.mcp.enabled else "not_connected",
                                                "tools": [], "error": None})
                servers_info.append({
                    "name": srv.name,
                    "transport": srv.transport,
                    "url": srv.url,
                    "command": srv.command,
                    "protocol_version": srv.protocol_version,
                    "status": st["status"],
                    "tools": st.get("tools", []),
                    "error": st.get("error"),
                })
            _json_reply(self, 200, {
                "mcp_enabled": cfg.mcp.enabled,
                "protocol_version": cfg.mcp.protocol_version,
                "servers": servers_info,
                "count": len(servers_info),
            })
        elif self.path.startswith("/api/tools"):
            reg = get_runtime().registry
            tool_data = []
            for t_name in sorted(reg.list_tools()):
                t_obj = reg.get(t_name)
                tool_data.append({
                    "name": t_name,
                    "description": getattr(t_obj, "description", ""),
                    "risk": getattr(t_obj, "risk", ""),
                    "enabled": t_name not in DISABLED_TOOLS,
                })
            _json_reply(self, 200, {"tools": tool_data, "disabled": sorted(DISABLED_TOOLS)})
        elif self.path.startswith("/api/adapters"):
            adapters = gateway.list_adapters(probe="probe=1" in self.path)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"adapters": adapters}).encode("utf-8"))
        elif self.path.startswith("/api/sessions/history"):
            from urllib.parse import urlparse, parse_qs
            query = parse_qs(urlparse(self.path).query)
            session_id = query.get("session_id", ["default"])[0]
            me = self.current_user()
            sess = session_mgr.get_session(session_id)
            if sess and not self._session_owner_ok(me, sess):
                self._deny(403, "This session belongs to another user")
                return
            if not sess:
                sess = session_mgr.get_or_create(session_id, user_id=self._effective_user_id(me, None))
            data = sess.to_dict()
            data["turns"] = sess.working_memory.get_context()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(data).encode("utf-8"))
        elif self.path.startswith("/api/sessions"):
            from urllib.parse import urlparse, parse_qs
            query = parse_qs(urlparse(self.path).query)
            user_id = query.get("user_id", [None])[0]
            me = self.current_user()
            if not self.is_admin(me):
                user_id = me.username
            sessions = session_mgr.list_sessions(user_id=user_id)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"sessions": sessions}).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def _route_post(self):
        if self.path == "/api/scheduler/pattern/recurring":
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            data = json.loads(raw_body)
            task_id = data.get("task_id", f"news_{int(time.time())}")
            interval_hours = float(data.get("interval_hours", 6.0))
            topic = data.get("topic", "Agentic AI advancements")
            AutonomousSchedulerPatterns.schedule_recurring_news_digest(
                scheduler=scheduler,
                task_id=task_id,
                interval_hours=interval_hours,
                topic=topic
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success", "task_id": task_id, "type": "interval"}).encode("utf-8"))
            return

        elif self.path == "/api/scheduler/pattern/onetime":
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            data = json.loads(raw_body)
            task_id = data.get("task_id", f"email_{int(time.time())}")
            target_time = data.get("target_time", "13:00")
            recipient = data.get("recipient", "user_x@example.com")
            subject = data.get("subject", "Status Update")
            AutonomousSchedulerPatterns.schedule_one_time_email(
                scheduler=scheduler,
                task_id=task_id,
                target_time=target_time,
                recipient=recipient,
                subject=subject
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success", "task_id": task_id, "type": "once", "target_time": target_time}).encode("utf-8"))
            return

        elif self.path == "/api/scheduler/pattern/event_email_telegram":
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            data = json.loads(raw_body)
            task_id = data.get("task_id", f"mail_tg_{int(time.time())}")
            chat_id = data.get("telegram_chat_id", "@user_alerts")
            AutonomousSchedulerPatterns.schedule_email_to_telegram_alert(
                scheduler=scheduler,
                task_id=task_id,
                telegram_chat_id=chat_id
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success", "task_id": task_id, "type": "event", "event_name": "mail_arrived"}).encode("utf-8"))
            return

        elif self.path == "/api/scheduler/event/trigger":
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            data = json.loads(raw_body)
            event_name = data.get("event_name", "mail_arrived")
            payload = data.get("payload", {})
            results = scheduler.trigger_event(event_name, payload)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success", "triggered_count": len(results), "results": results}).encode("utf-8"))
            return

        if self.path == "/api/mcp/servers":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                from octopussy.config import MCPServerConfig
                cfg = get_config()
                srv_name = str(data.get("name") or f"mcp_{len(cfg.mcp.servers) + 1}").strip()
                if any(s_.name == srv_name for s_ in cfg.mcp.servers):
                    _json_reply(self, 409, {"error": f"MCP server '{srv_name}' already exists"})
                    return
                command = data.get("command")
                if isinstance(command, str):
                    import shlex
                    command = shlex.split(command)
                new_srv = MCPServerConfig(
                    name=srv_name,
                    transport=data.get("transport", "http" if data.get("url") else "stdio"),
                    command=command,
                    url=data.get("url"),
                    protocol_version=data.get("protocol_version", cfg.mcp.protocol_version),
                    env=data.get("env") or {},
                    timeout=int(data.get("timeout", 30)),
                    auth_token_env=data.get("auth_token_env"),
                )
            except Exception as e:
                _json_reply(self, 400, {"error": f"Invalid MCP server definition: {e}"})
                return
            rt = get_runtime()
            with _RUNTIME_LOCK:
                try:
                    info = _connect_mcp_server(rt, new_srv)
                except Exception as e:
                    logger.warning("MCP server %s could not be connected: %s", srv_name, e)
                    _json_reply(self, 502, {"error": f"MCP server '{srv_name}' could not be connected: {e}"})
                    return
                cfg.mcp.servers.append(new_srv)
                persisted_state.save_mcp_server(cfg, {
                    "name": new_srv.name, "transport": new_srv.transport, "command": new_srv.command,
                    "url": new_srv.url, "protocol_version": new_srv.protocol_version, "env": new_srv.env,
                    "timeout": new_srv.timeout, "auth_token_env": new_srv.auth_token_env})
            _json_reply(self, 200, {
                "status": "success",
                "message": f"MCP server '{srv_name}' connected, {len(info['tools'])} tools imported.",
                "server": {"name": srv_name, "transport": new_srv.transport, "url": new_srv.url,
                           "command": new_srv.command, "protocol_version": new_srv.protocol_version,
                           "tools": info["tools"], "server_info": info["server_info"]},
            })
            return
        elif self.path == "/api/config":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                cfg = get_config()
                if "jev_state" in data:
                    st = data["jev_state"]
                    cfg.jev.enabled = (st == "enabled")
                    setattr(cfg.jev, "available", st != "unavailable")
                elif "jev_enabled" in data:
                    cfg.jev.enabled = bool(data["jev_enabled"])
                jev_state = "enabled" if cfg.jev.enabled else ("unavailable" if not getattr(cfg.jev, "available", True) else "bypass")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "jev_enabled": cfg.jev.enabled, "jev_state": jev_state, "jev_available": getattr(cfg.jev, "available", True)}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
            return
        elif self.path == "/api/scheduler":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                task_id = data.get("task_id", f"task_{int(time.time())}")
                name = data.get("name", "Scheduled Task")
                action_type = data.get("action_type", "system_diagnosis")
                trigger_type = data.get("trigger_type", "interval")
                interval_seconds = float(data.get("interval_seconds") or 60.0)
                payload = data.get("payload") or {}
                task = scheduler.add_task(
                    task_id=task_id,
                    name=name,
                    action_type=action_type,
                    action_payload=payload,
                    trigger_type=trigger_type,
                    interval_seconds=interval_seconds,
                    delay_seconds=float(data.get("delay_seconds") or 0.0),
                    execute_at=data.get("execute_at"),
                    event_name=data.get("event_name"),
                    description=data.get("description") or "",
                    at=data.get("at"),
                    time_of_day=data.get("time_of_day") or "",
                    weekdays=data.get("weekdays"),
                )
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "task": task.to_dict()}).encode("utf-8"))
            except ValueError as e:  # invalid schedule or missing description
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/scheduler/run_now":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                task_id = data.get("task_id")
                if data.get("background"):
                    if task_id not in scheduler.tasks:
                        raise KeyError(f"Task {task_id} not found")
                    # Agent tasks take minutes on local models: run in the background,
                    # the result appears in /api/scheduler/history.
                    threading.Thread(target=scheduler.run_task_now, args=(task_id,), daemon=True).start()
                    payload_out = {"status": "started", "task_id": task_id}
                else:
                    payload_out = {"status": "ok", "result": scheduler.run_task_now(task_id)}
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(payload_out, default=str).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/scheduler/toggle":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                task_id = data.get("task_id")
                if task_id not in scheduler.tasks:
                    raise KeyError(f"Task {task_id} not found")
                enabled = data.get("enabled")
                state = scheduler.toggle_task(task_id, None if enabled is None else bool(enabled))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "enabled": state}).encode("utf-8"))
            except Exception as e:
                self.send_response(404 if isinstance(e, KeyError) else 500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/scheduler/delete":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                task_id = data.get("task_id")
                deleted = scheduler.remove_task(task_id)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "deleted": deleted}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/tools/permissions":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            data = json.loads(body) if body else {}
            disabled = data.get("disabled", [])
            DISABLED_TOOLS.clear()
            for d in disabled:
                DISABLED_TOOLS.add(str(d).strip())
            persisted_state.save_disabled_tools(get_config(), DISABLED_TOOLS)
            logger.info(f"Updated DISABLED_TOOLS policy: {DISABLED_TOOLS}")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "disabled": list(DISABLED_TOOLS)}).encode("utf-8"))
        elif self.path == "/api/adapters/configure":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                adapter_name = data.get("adapter_name")
                enabled = data.get("enabled")
                settings = data.get("settings")
                info = gateway.configure_adapter(adapter_name, enabled=enabled, settings=settings)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "adapter": info}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/users":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                user_id = self._effective_user_id(self.current_user(), data.get("user_id", "default_user").strip())
                session_mgr.create_session(user_id=user_id, title=f"Workspace ({user_id})")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "user_id": user_id}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/sessions":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                user_id = self._effective_user_id(self.current_user(), data.get("user_id", "default_user"))
                title = data.get("title", "New Session")
                llm_config = data.get("llm_config")
                sess = session_mgr.create_session(user_id=user_id, title=title, llm_config=llm_config)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "session": sess.to_dict()}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/llm/configure":
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            try:
                data = json.loads(raw_body)
                scope = data.get("scope", "session")
                session_id = data.get("session_id", "default")
                llm_cfg = data.get("llm", {})
                me = self.current_user()
                if scope == "global" and not self.is_admin(me):
                    self._deny(403, "Admin role required to change the global LLM")
                    return
                existing = session_mgr.get_session(session_id)
                if existing and not self._session_owner_ok(me, existing):
                    self._deny(403, "This session belongs to another user")
                    return

                # Update session
                sess = existing or session_mgr.get_or_create(session_id, user_id=self._effective_user_id(me, None))
                sess.llm_config = llm_cfg

                # Update global config if scope is global
                if scope == "global":
                    global_cfg = get_config()
                    if "provider" in llm_cfg:
                        global_cfg.llm.provider = llm_cfg["provider"]
                    if "model" in llm_cfg:
                        global_cfg.llm.model = llm_cfg["model"]
                    if "base_url" in llm_cfg:
                        global_cfg.llm.base_url = llm_cfg["base_url"]
                    if "api_key" in llm_cfg:
                        global_cfg.llm.api_key = llm_cfg["api_key"]
                    if "fallback_provider" in llm_cfg:
                        global_cfg.llm.fallback_provider = llm_cfg["fallback_provider"]
                    if "fallback_model" in llm_cfg:
                        global_cfg.llm.fallback_model = llm_cfg["fallback_model"]
                    if "fallback_base_url" in llm_cfg:
                        global_cfg.llm.fallback_base_url = llm_cfg["fallback_base_url"]
                    if "fallback_api_key" in llm_cfg:
                        global_cfg.llm.fallback_api_key = llm_cfg["fallback_api_key"]
                session_mgr.persist(sess)

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "scope": scope, "session": sess.to_dict()}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
            return

        elif self.path == "/api/sessions/configure_llm":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                session_id = data.get("session_id", "default")
                llm_config = data.get("llm_config")
                me = self.current_user()
                existing = session_mgr.get_session(session_id)
                if existing and not self._session_owner_ok(me, existing):
                    self._deny(403, "This session belongs to another user")
                    return
                sess = existing or session_mgr.get_or_create(session_id, user_id=self._effective_user_id(me, None))
                sess.llm_config = llm_config
                session_mgr.persist(sess)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "session": sess.to_dict()}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/sessions/delete":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                session_id = data.get("session_id")
                existing = session_mgr.get_session(session_id)
                if existing and not self._session_owner_ok(self.current_user(), existing):
                    self._deny(403, "This session belongs to another user")
                    return
                success = session_mgr.delete_session(session_id)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "deleted": success}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/execute":
            self._handle_execute()

        elif self.path == "/api/diagnose":
            report = SelfDiagnosisEngine.diagnose_and_repair(auto_repair=True)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(report).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    # ------------------------------------------------------------------
    def _handle_execute(self):
        """
        Run one task with the guarded ReACT agent of the shared runtime:
        the session's real LLM, built-in/polyglot/MCP tools, skills, guardrails.
        No simulated answers: a missing or failing LLM is reported as an error.
        """
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(body) if body else {}
        except ValueError as e:
            _json_reply(self, 400, {"error": f"Invalid JSON: {e}", "output": ""})
            return
        task = str(data.get("task", "")).strip()
        me = self.current_user()
        user_id = self._effective_user_id(me, data.get("user_id", "default_user"))
        # Without an explicit session every logged-in user gets an own default session.
        session_id = data.get("session_id") or ("default" if self.is_admin(me) or not login_required()
                                                else f"default-{user_id}")
        stream_mode = bool(data.get("stream", False) or "text/event-stream" in self.headers.get("Accept", ""))
        if not task:
            _json_reply(self, 400, {"error": "Empty task", "output": ""})
            return
        try:
            attachment_objs = [Attachment.from_dict(a) for a in data.get("attachments", [])]
        except Exception as e:
            _json_reply(self, 400, {"error": f"Invalid attachment: {e}", "output": ""})
            return

        start = time.perf_counter()
        cfg = get_config()
        existing = session_mgr.get_session(session_id)
        if existing and not self._session_owner_ok(me, existing):
            _json_reply(self, 403, {"error": "This session belongs to another user", "output": ""})
            return
        sess = existing or session_mgr.get_or_create(session_id=session_id, user_id=user_id)
        sess.last_active = time.time()
        context = [Message(role=t["role"], content=t["content"])
                   for t in sess.working_memory.get_context() if t.get("role") in ("user", "assistant")]

        # Jev: real System-1 routing hint only; it never answers in place of the agent.
        reflex_action, confidence, jev_note = "none", None, "Jev disabled"
        if cfg.jev.enabled:
            try:
                dec = JevSystem1Proxy(cfg.jev).decide(task)
                reflex_action, confidence = dec.choice, dec.confidence
                jev_note = f"Jev hint: {dec.choice} ({dec.confidence:.2f}, {dec.latency_ms} ms)"
            except JevUnavailableError as e:
                jev_note = f"Jev hint unavailable: {e}"

        from octopussy.llm.budgeted import with_budget, get_budget_manager
        # Token budget of the signed-in user (or of the workspace user without login).
        budget_user = me.username if login_required() else sess.user_id
        try:
            llm = with_budget(sess.get_llm_provider(), budget_user, cfg)
            model_name = llm.get_model_name()
        except LLMNotConfiguredError as e:
            self._execute_error(stream_mode, 503, str(e), sess, start, "none")
            return
        if cfg.security.per_user_token_budget or cfg.security.global_token_budget:
            try:
                get_budget_manager(cfg).ensure_available(budget_user, 1)
            except TokenBudgetExceededError as e:
                self._execute_error(stream_mode, 429, str(e), sess, start, model_name)
                return

        rt = get_runtime()
        from octopussy.runtime import build_harness, create_agent
        # RBAC: role "user" is capped at security.user_max_risk; tools disabled in the UI are denied.
        role = "admin" if self.is_admin(me) else "user"
        harness = build_harness(cfg, approver=None, role=role, extra_deny=DISABLED_TOOLS)
        engine = str(data.get("engine") or cfg.workflows.default_engine)
        try:
            iterations = max(1, min(int(data.get("max_iterations") or cfg.workflows.max_iterations), 50))
        except (TypeError, ValueError):
            iterations = cfg.workflows.max_iterations
        try:
            agent = create_agent(cfg, llm, rt, "Octopussy",
                                 instructions=(f"You assist user '{sess.user_id}' in session '{sess.title}'. "
                                               "Use tools when they help; never invent tool results."),
                                 engine=engine, max_iterations=iterations)
        except ValueError as e:
            self._execute_error(stream_mode, 400, str(e), sess, start, model_name)
            return
        agent.harness = harness
        engine_label = "Plan-and-Execute" if engine == "plan_execute" else "ReACT"
        reasoning = f"{engine_label} agent with {model_name} (role {role}). {jev_note}."
        meta = {
            "action": "react_agent",
            "reflex_action": reflex_action,
            "confidence": confidence,
            "reasoning": reasoning,
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
            "llm_provider": model_name,
            "session_id": sess.session_id,
            "user_id": sess.user_id,
        }
        steps: List[Dict[str, str]] = []

        if stream_mode:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self._send_sse("metadata", meta)

        def on_step(phase: str, detail: str):
            steps.append({"phase": phase, "detail": detail})
            if stream_mode:
                try:
                    self._send_sse("step", {"phase": phase, "detail": detail})
                except OSError:
                    pass

        agent.add_listener(on_step)
        sess.working_memory.add_turn("user", task, attachments=[a.to_dict() for a in attachment_objs])
        try:
            output_text = agent.run(task, context=context, attachments=attachment_objs)
        except TokenBudgetExceededError as e:
            session_mgr.persist(sess)
            if stream_mode:
                self._send_sse("error", {"error": str(e), "steps": steps})
                self.close_connection = True
            else:
                _json_reply(self, 429, {**meta, "error": str(e), "output": "", "steps": steps})
            return
        except Exception as e:
            logger.warning("Agent run failed: %s", e)
            session_mgr.persist(sess)
            if stream_mode:
                self._send_sse("error", {"error": f"{type(e).__name__}: {e}", "steps": steps})
                self.close_connection = True
            else:
                _json_reply(self, 502, {**meta, "error": f"{type(e).__name__}: {e}", "output": "",
                                        "steps": steps})
            return

        sess.working_memory.add_turn("assistant", output_text)
        session_mgr.persist(sess)
        latency = round((time.perf_counter() - start) * 1000.0, 2)
        if stream_mode:
            self._send_sse("token", {"token": output_text})
            self._send_sse("done", {"output": output_text, "latency_ms": latency,
                                    "session_id": sess.session_id, "llm_provider": model_name})
            self.close_connection = True
            return
        _json_reply(self, 200, {**meta, "latency_ms": latency, "output": output_text, "steps": steps})

    def _send_sse(self, evt: str, payload: Dict[str, Any]) -> None:
        self.wfile.write(f"event: {evt}\ndata: {json.dumps(payload, default=str)}\n\n".encode("utf-8"))
        self.wfile.flush()

    def _execute_error(self, stream_mode: bool, status: int, message: str, sess, start, provider: str) -> None:
        if stream_mode:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("Connection", "close")
            self.end_headers()
            self._send_sse("error", {"error": message})
            self.close_connection = True
            return
        _json_reply(self, status, {"error": message, "output": "", "session_id": sess.session_id,
                                   "llm_provider": provider,
                                   "latency_ms": round((time.perf_counter() - start) * 1000.0, 2)})

def run_server(host: str = "127.0.0.1", port: int = 8080):
    """
    Serve the console. Default 127.0.0.1 (this computer only); use 0.0.0.0 only behind
    login (security.require_login) and preferably a TLS reverse proxy.
    """
    if host not in ("127.0.0.1", "localhost", "::1") and not login_required():
        logger.warning("Web console on %s without login: everybody who reaches the port acts as admin.", host)
    if login_required():
        auth = get_auth()
        if auth.generated_admin_key_file:
            print(f"Admin API key written to {auth.generated_admin_key_file}")
    server = ThreadingHTTPServer((host, port), OctopussyHandler)
    server.daemon_threads = True
    logger.info(f"Octopussy Multi-Threaded Web Console running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Stopping Web Console...")
        server.server_close()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_server()
