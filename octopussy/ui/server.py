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
"""

import os
import json
import time
import logging
import threading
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

logger = logging.getLogger("octopussy.ui")

session_mgr = SessionManager.get_instance()
scheduler = TaskScheduler.get_instance()
scheduler.start()
gateway = ChannelGateway.get_instance()
DISABLED_TOOLS = set()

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
      <div>• Periodic interval & one-off delayed tasks</div>
      <div>• Background audit & automatic execution</div>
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
          <input type="text" id="modal-model" placeholder="e.g. openai/gpt-4o-mini, anthropic/claude-3.5-sonnet">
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
        Schedule recurring interval tasks, one-off delayed actions, or background health audits.
      </p>

      <div style="background: rgba(255,255,255,0.03); border: 1px solid var(--border); border-radius: 8px; padding: 12px; display: flex; flex-direction: column; gap: 10px;">
        <b>New Scheduled Task</b>
        <div style="display: flex; gap: 10px;">
          <input type="text" id="sched-name" class="input-field" style="padding: 8px 10px; font-size: 0.8rem;" placeholder="Task Name (e.g. Health Audit)">
          <select id="sched-type" class="presentation-select" style="padding: 8px 10px; font-size: 0.8rem;">
            <option value="system_diagnosis">System Diagnosis & Repair</option>
            <option value="agent_task">Autonomous Agent Task</option>
            <option value="wiki_index">Wiki Graph Reindex</option>
          </select>
        </div>
        <div style="display: flex; gap: 10px; align-items: center;">
          <label style="font-size: 0.75rem; color: var(--text-muted);">Interval (sec):</label>
          <input type="number" id="sched-interval" class="input-field" style="width: 100px; padding: 6px 10px; font-size: 0.8rem;" value="60">
          <button class="action-btn primary" onclick="createScheduledTask()" style="margin-left: auto;">+ Add Task</button>
        </div>
      </div>

      <div class="section-title">Active Scheduled Tasks</div>
      <div id="scheduler-task-list" style="display: flex; flex-direction: column; gap: 8px; max-height: 220px; overflow-y: scroll;">
        <!-- Injected tasks -->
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

  <script src="/static/app.js?v=3"></script>
</body>
</html>
"""

class OctopussyHandler(SimpleHTTPRequestHandler):
    def address_string(self):
        """Avoid slow socket.getfqdn() reverse DNS lookups on corporate / VPN networks."""
        return self.client_address[0]

    def do_GET(self):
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
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"users": users}).encode("utf-8"))
        elif self.path.startswith("/api/scheduler"):
            tasks = scheduler.list_tasks()
            history = scheduler.execution_history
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
            sess = session_mgr.get_session(session_id)
            if not sess:
                sess = session_mgr.get_or_create(session_id)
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
            sessions = session_mgr.list_sessions(user_id=user_id)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"sessions": sessions}).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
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
                interval_seconds = float(data.get("interval_seconds", 60.0))
                payload = data.get("payload", {})
                task = scheduler.add_task(
                    task_id=task_id,
                    name=name,
                    action_type=action_type,
                    action_payload=payload,
                    trigger_type=trigger_type,
                    interval_seconds=interval_seconds
                )
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "task": task.to_dict()}).encode("utf-8"))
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
                record = scheduler.run_task_now(task_id)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok", "result": record}).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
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
                user_id = data.get("user_id", "default_user").strip()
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
                user_id = data.get("user_id", "default_user")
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

                # Update session
                sess = session_mgr.get_or_create(session_id)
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
                sess = session_mgr.get_or_create(session_id)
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
        session_id = data.get("session_id", "default")
        user_id = data.get("user_id", "default_user")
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
        sess = session_mgr.get_or_create(session_id=session_id, user_id=user_id)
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

        try:
            llm = sess.get_llm_provider()
            model_name = llm.get_model_name()
        except LLMNotConfiguredError as e:
            self._execute_error(stream_mode, 503, str(e), sess, start, "none")
            return

        rt = get_runtime()
        harness = None
        from octopussy.runtime import build_harness
        harness = build_harness(cfg, approver=None)
        harness.policy.deny |= set(DISABLED_TOOLS)
        agent = ReACTAgent("Octopussy", llm, rt.registry, harness=harness, skills=rt.skills,
                           instructions=(f"You assist user '{sess.user_id}' in session '{sess.title}'. "
                                         "Use tools when they help; never invent tool results."),
                           max_iterations=int(data.get("max_iterations", 8)))
        reasoning = f"ReACT agent with {model_name}. {jev_note}."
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

def run_server(host: str = "0.0.0.0", port: int = 8080):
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
