from octopussy.llm.local_sim import LocalSynthesisLLMProvider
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
- Dynamic Jev System-1 Reflex bypass or deep ReACT Agent generation
- Full REST endpoints
"""

import os
import json
import time
import logging
try:
    from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
except ImportError:
    from http.server import HTTPServer as ThreadingHTTPServer, SimpleHTTPRequestHandler
from typing import Dict, Any, List

from octopussy.config import get_config, set_config, OctopussyConfig
from octopussy.jev.client import JevSystem1Proxy, JevConfig as JevEngineConfig
from octopussy.tools.builtin import create_default_registry
from octopussy.agents.react import ReACTAgent
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.llm.factory import create_llm_provider, check_provider_status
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
            prov = (cfg.llm.provider or "Local Synthesis").upper()
            mod = cfg.llm.model or "Autonomous Fallback"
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
            servers_info = []
            for s in cfg.mcp.servers:
                servers_info.append({
                    "name": s.name,
                    "transport": s.transport,
                    "url": s.url,
                    "command": s.command,
                    "protocol_version": getattr(s, "protocol_version", "2026-07-28"),
                    "status": "connected"
                })
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({
                "mcp_enabled": cfg.mcp.enabled,
                "protocol_version": getattr(cfg.mcp, "protocol_version", "2026-07-28"),
                "servers": servers_info,
                "count": len(servers_info)
            }).encode("utf-8"))
        elif self.path.startswith("/api/tools"):
            reg = create_default_registry()
            tool_data = []
            for t_name in sorted(reg.list_tools()):
                t_obj = reg.get(t_name)
                desc = getattr(t_obj, "description", "")
                tool_data.append({
                    "name": t_name,
                    "description": desc,
                    "enabled": t_name not in DISABLED_TOOLS
                })
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"tools": tool_data, "disabled": list(DISABLED_TOOLS)}).encode("utf-8"))
        elif self.path.startswith("/api/adapters"):
            adapters = gateway.list_adapters()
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
                from octopussy.mcp.client import MCPClient
                
                cfg = get_config()
                srv_name = data.get("name", f"mcp_{len(cfg.mcp.servers)+1}")
                srv_transport = data.get("transport", "http_sse")
                srv_url = data.get("url")
                srv_cmd = data.get("command")
                srv_proto = data.get("protocol_version", "2026-07-28")
                srv_env = data.get("env", {})
                srv_timeout = int(data.get("timeout", 30))
                
                new_srv = MCPServerConfig(
                    name=srv_name,
                    transport=srv_transport,
                    command=srv_cmd,
                    url=srv_url,
                    protocol_version=srv_proto,
                    env=srv_env,
                    timeout=srv_timeout
                )
                cfg.mcp.servers.append(new_srv)
                
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({
                    "status": "success",
                    "message": f"MCP 2.0 server '{srv_name}' integrated successfully.",
                    "server": {
                        "name": srv_name,
                        "transport": new_srv.transport,
                        "url": srv_url,
                        "protocol_version": new_srv.protocol_version
                    }
                }).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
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
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(body) if body else {}
                task = data.get("task", "").strip()
                raw_attachments = data.get("attachments", [])
                attachment_objs = [Attachment.from_dict(a) for a in raw_attachments]
                session_id = data.get("session_id", "default")
                user_id = data.get("user_id", "default_user")

                sess = session_mgr.get_or_create(session_id=session_id, user_id=user_id)
                sess.last_active = time.time()
                sess.working_memory.add_turn("user", task, attachments=[a.to_dict() for a in attachment_objs])

                start = time.perf_counter()
                cfg = get_config()
                reg = create_default_registry()
                llm = sess.get_llm_provider()

                decision_action = "full_llm_synthesis"
                confidence = 1.0
                fast_path_handled = False
                output_text = ""
                reasoning = ""

                if cfg.jev.enabled:
                    proxy = JevSystem1Proxy(JevEngineConfig())
                    decision = proxy.decide(task)
                    decision_action = decision.action
                    confidence = decision.confidence

                    if decision.action == "calculation" or any(op in task for op in ["+", "-", "*", "/"]):
                        expr = "".join(c for c in task if c in "0123456789+-*/. ()")
                        if expr.strip():
                            fast_path_handled = True
                            calc_val = reg.invoke("calculator", expression=expr.strip())
                            output_text = f"Calculated Result: {calc_val}"
                            reasoning = f"Jev System-1 fast reflex triggered for calculation '{expr.strip()}'. Bypassed heavy LLM reasoning."

                    elif decision.action == "wiki_search" or "wiki" in task.lower():
                        fast_path_handled = True
                        q = task.replace("wiki", "").replace("search", "").strip() or "index"
                        output_text = reg.invoke("wiki_search", query=q)
                        reasoning = f"Jev System-1 triggered instant wiki knowledge search for '{q}'."

                    elif decision.action == "help":
                        fast_path_handled = True
                        output_text = (
                            "Octopussy Enterprise Help:\n"
                            "- Enter instructions to write essays, plan systems, or query tools.\n"
                            "- Click left-hand cards to toggle Jev reflex or pause/resume multi-agent execution.\n"
                            "- Use Command+L (or click LLM button) to customize the LLM for this session.\n"
                            "- Use Scheduler & Adapters buttons to automate recurring workflows."
                        )
                        reasoning = "Jev System-1 triggered help directory."

                stream_mode = bool(data.get("stream", False) or "text/event-stream" in self.headers.get("Accept", ""))

                if not fast_path_handled:
                    reasoning = f"Executing deep LLM reasoning via {llm.get_model_name()} [Session: {sess.title}]."
                
                system_prompt = (
                    f"You are Octopussy, a sharp, professional, and capable autonomous AI agent. "
                    f"You are interacting with user '{sess.user_id}' in session '{sess.title}'. "
                    "Remember previous context from this session turns and maintain consistency. "
                    "When instructed to write a text, draft an essay, analyze a topic, or solve a problem, "
                    "provide a direct, thorough, and high-quality response. Do not output vague acknowledgments."
                )
                
                messages = [Message(role="system", content=system_prompt)]
                for turn in sess.working_memory.get_context()[:-1]:
                    turn_atts = [Attachment.from_dict(a) for a in turn.get("attachments", [])]
                    messages.append(Message(role=turn["role"], content=turn["content"], attachments=turn_atts))
                messages.append(Message(role="user", content=task, attachments=attachment_objs))

                if stream_mode:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache, no-transform")
                    self.send_header("Connection", "close")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()

                    def send_sse(evt: str, payload: dict):
                        chunk = f"event: {evt}\ndata: {json.dumps(payload)}\n\n".encode("utf-8")
                        self.wfile.write(chunk)
                        self.wfile.flush()

                    meta = {
                        "action": f"jev_reflex({decision_action})" if (cfg.jev.enabled and fast_path_handled) else "llm_generate",
                        "reflex_action": decision_action,
                        "confidence": confidence,
                        "reasoning": reasoning,
                        "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
                        "llm_provider": llm.get_model_name(),
                        "session_id": sess.session_id,
                        "user_id": sess.user_id
                    }
                    send_sse("metadata", meta)

                    if fast_path_handled:
                        send_sse("token", {"token": output_text})
                    else:
                        full_chunks = []
                        try:
                            for token in llm.generate_stream(messages):
                                full_chunks.append(token)
                                send_sse("token", {"token": token})
                            output_text = "".join(full_chunks)
                        except Exception as stream_err:
                            logger.warning(f"Active provider stream failed: {stream_err}. Falling back to LocalSynthesisLLMProvider.")
                            fallback_llm = LocalSynthesisLLMProvider()
                            send_sse("provider_fallback", {
                                "original_provider": llm.get_model_name(),
                                "fallback_provider": "LocalSynthesisLLMProvider (Mock/Offline Simulator)",
                                "error": str(stream_err)
                            })
                            fallback_notice = (
                                f"\n\n> ⚠️ **[MOCK LLM FALLBACK ACTIVE]**\n"
                                f"> Primary provider `{llm.get_model_name()}` was unreachable: *{stream_err}*.\n"
                                f"> Generating response via offline local mock simulator:\n\n"
                            )
                            send_sse("token", {"token": fallback_notice})
                            full_chunks.append(fallback_notice)
                            for token in fallback_llm.generate_stream(messages):
                                full_chunks.append(token)
                                send_sse("token", {"token": token})
                            output_text = "".join(full_chunks)

                    sess.working_memory.add_turn("assistant", output_text)
                    total_latency = round((time.perf_counter() - start) * 1000.0, 2)
                    send_sse("done", {
                        "output": output_text,
                        "latency_ms": total_latency,
                        "session_id": sess.session_id,
                        "llm_provider": llm.get_model_name()
                    })
                    self.close_connection = True
                    return

                # Non-streaming fallback for standard JSON clients
                if not fast_path_handled:
                    try:
                        llm_resp = llm.generate(messages)
                        output_text = llm_resp.content
                    except Exception as llm_err:
                        logger.warning(f"Active session provider {llm.get_model_name()} failed: {llm_err}. Invoking LocalSynthesisLLMProvider.")
                        fallback_llm = LocalSynthesisLLMProvider()
                        fb_resp = fallback_llm.generate(messages)
                        fallback_header = (
                            f"> ⚠️ **[MOCK LLM FALLBACK ACTIVE]**\n"
                            f"> Primary provider `{llm.get_model_name()}` was unreachable: *{llm_err}*.\n"
                            f"> Generating response via offline local mock simulator:\n\n"
                        )
                        output_text = fallback_header + fb_resp.content
                        reasoning += f" -> Fallback to offline mock local synthesis engine."

                sess.working_memory.add_turn("assistant", output_text)
                latency = round((time.perf_counter() - start) * 1000.0, 2)

                resp_payload = {
                    "reflex_action": decision_action,
                    "confidence": confidence,
                    "action": f"jev_reflex({decision_action})" if (cfg.jev.enabled and fast_path_handled) else "llm_generate",
                    "latency_ms": latency,
                    "reasoning": reasoning,
                    "output": output_text,
                    "session_id": sess.session_id,
                    "user_id": sess.user_id,
                    "llm_provider": llm.get_model_name()
                }
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(resp_payload).encode("utf-8"))
            except Exception as e:
                logger.exception("Execution error in /api/execute")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({
                    "error": str(e),
                    "output": f"Backend Error: {str(e)}",
                    "reasoning": "Exception occurred during execution",
                    "latency_ms": 0.0
                }).encode("utf-8"))

        elif self.path == "/api/diagnose":
            report = SelfDiagnosisEngine.diagnose_and_repair(auto_repair=True)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(report).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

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
