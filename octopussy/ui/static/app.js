// Login: every API call that answers 401 sends the browser to the login page.
(function installAuthAwareFetch() {
  const plainFetch = window.fetch.bind(window);
  window.fetch = async function(input, init) {
    const res = await plainFetch(input, Object.assign({credentials: 'same-origin'}, init || {}));
    const url = (typeof input === 'string') ? input : (input && input.url) || '';
    if (res.status === 401 && url.indexOf('/api/login') === -1) {
      window.location.href = '/login';
    }
    return res;
  };
})();

async function logout() {
  try { await fetch('/api/logout', {method: 'POST'}); } catch (e) {}
  window.location.href = '/login';
}
window.logout = logout;


    // Concurrent Sessions Toggle logic
    let concurrentSessionsEnabled = true;
    let sessionsPanelCollapsed = false;

    function toggleConcurrentSessionsPanel() {
      sessionsPanelCollapsed = !sessionsPanelCollapsed;
      const panel = document.getElementById('session-panel-container');
      const toggleBtn = document.getElementById('concurrent-sessions-toggle-btn');
      if (panel) {
        panel.style.display = sessionsPanelCollapsed ? 'none' : 'flex';
      }
      if (toggleBtn) {
        toggleBtn.textContent = sessionsPanelCollapsed ? 'SESSIONS: HIDDEN' : (concurrentSessionsEnabled ? 'CONCURRENT: ON' : 'SINGLE MODE');
        toggleBtn.style.color = sessionsPanelCollapsed ? 'var(--text-muted)' : 'var(--accent-cyan)';
      }
    }

    function toggleConcurrentSessionsMode() {
      concurrentSessionsEnabled = !concurrentSessionsEnabled;
      const modeBtn = document.getElementById('session-mode-btn');
      const toggleBtn = document.getElementById('concurrent-sessions-toggle-btn');
      if (modeBtn) {
        modeBtn.textContent = concurrentSessionsEnabled ? 'Mode: Multi' : 'Mode: Single';
        modeBtn.style.color = concurrentSessionsEnabled ? 'var(--accent-cyan)' : 'var(--accent-amber)';
      }
      if (toggleBtn) {
        toggleBtn.textContent = concurrentSessionsEnabled ? 'CONCURRENT: ON' : 'SINGLE MODE';
        toggleBtn.style.color = concurrentSessionsEnabled ? 'var(--accent-cyan)' : 'var(--accent-amber)';
      }
      console.log('Concurrent sessions mode changed:', concurrentSessionsEnabled ? 'Concurrent Multi-Session' : 'Single Session Lock');
    }
    window.toggleConcurrentSessionsPanel = toggleConcurrentSessionsPanel;
    window.toggleConcurrentSessionsMode = toggleConcurrentSessionsMode;

function safeStorageGet(key, fallback) {
      try {
        const val = localStorage.getItem(key);
        return val !== null ? val : fallback;
      } catch (e) {
        return fallback;
      }
    }

    function safeStorageSet(key, val) {
      try {
        localStorage.setItem(key, val);
      } catch (e) {}
    }

    let runtimeActive = true;
    let jevActive = true;
    let currentUserId = "default_user";
    let currentSessionId = "default";
    let sessionsCache = [];
    let presentationMode = safeStorageGet("octopussy_display_mode", "soft");

    try {
      const presSelect = document.getElementById("presentation-select");
      if (presSelect) presSelect.value = presentationMode;
      const presBadge = document.getElementById("display-mode-badge");
      if (presBadge) presBadge.textContent = presentationMode === "sudden" ? "INSTANT POP" : "LIVE STREAM";
    } catch (e) {}

    function onPresentationModeChanged() {
      try {
        presentationMode = document.getElementById("presentation-select").value;
        safeStorageSet("octopussy_display_mode", presentationMode);
        document.getElementById("display-mode-badge").textContent = presentationMode === "sudden" ? "INSTANT POP" : "LIVE STREAM";
      } catch (e) {}
    }

    // Scroll helpers
    function scrollSidebarToBottom() {
      const sb = document.getElementById("sidebar");
      sb.scrollTo({ top: sb.scrollHeight, behavior: 'smooth' });
    }
    function scrollSidebarToTop() {
      const sb = document.getElementById("sidebar");
      sb.scrollTo({ top: 0, behavior: 'smooth' });
    }
    function scrollFeedToBottom(forceImmediate = false) {
      const feed = document.getElementById("feed");
      if (forceImmediate) {
        feed.scrollTop = feed.scrollHeight;
      } else {
        feed.scrollTo({ top: feed.scrollHeight, behavior: 'smooth' });
      }
    }

    function escapeHtml(str) {
      if (!str) return '';
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
    }

            // Continuous Hands-Free Voice Assistant (STT & TTS with VAD Silence Detection)
    let voiceActive = false;
    let recognition = null;
    let isSpeaking = false;
    let isRecognizing = false;
    let voiceAutoExecuteTimer = null;
    let voiceSpeechBuffer = "";

    function initSpeechRecognition() {
      const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SpeechRecognition) {
        console.warn("SpeechRecognition API not available in this browser environment.");
        return null;
      }
      try {
        const rec = new SpeechRecognition();
        rec.continuous = true;
        rec.interimResults = true;
        rec.lang = "en-US";

        rec.onstart = function() {
          isRecognizing = true;
          updateVoiceUI();
        };

        rec.onresult = function(event) {
          if (isSpeaking) return; // avoid microphone picking up TTS speech output
          let interimText = "";
          let finalUtterance = "";

          for (let i = event.resultIndex; i < event.results.length; ++i) {
            const res = event.results[i];
            if (res.isFinal) {
              finalUtterance += (finalUtterance ? " " : "") + res[0].transcript.trim();
            } else {
              interimText += (interimText ? " " : "") + res[0].transcript.trim();
            }
          }

          if (finalUtterance) {
            voiceSpeechBuffer = (voiceSpeechBuffer ? voiceSpeechBuffer + " " : "") + finalUtterance;
          }

          const currentDisplayText = (voiceSpeechBuffer ? voiceSpeechBuffer + " " : "") + interimText;
          const taskInput = document.getElementById("task-input");

          if (taskInput && currentDisplayText.trim()) {
            // Keep text persistently visible in the input box!
            taskInput.value = currentDisplayText.trim();
          }

          // Debounce execution: wait 1.4 seconds of silence after speech before submitting
          if (voiceAutoExecuteTimer) {
            clearTimeout(voiceAutoExecuteTimer);
            voiceAutoExecuteTimer = null;
          }

          if (voiceSpeechBuffer.trim() || interimText.trim()) {
            voiceAutoExecuteTimer = setTimeout(function() {
              const textToExecute = voiceSpeechBuffer.trim() || (taskInput ? taskInput.value.trim() : "");
              if (textToExecute && voiceActive && !isSpeaking) {
                console.log("[Voice Execution Triggered]:", textToExecute);
                if (taskInput) {
                  taskInput.value = textToExecute;
                }
                voiceSpeechBuffer = "";
                executeTask();
              }
            }, 1400);
          }
        };

        rec.onerror = function(err) {
          console.warn("Speech recognition event:", err);
          if (err.error === "not-allowed" || err.error === "service-not-allowed") {
            alert("Microphone access was denied. Please allow microphone access in your browser settings to use voice.");
            voiceActive = false;
            updateVoiceUI();
          } else if (err.error === "no-speech") {
            // Non-fatal pause, keep listening
          }
        };

        rec.onend = function() {
          isRecognizing = false;
          if (voiceActive && !isSpeaking) {
            // Restart listening automatically to keep hands-free continuous loop
            setTimeout(function() {
              if (voiceActive && !isSpeaking && !isRecognizing) {
                try { rec.start(); } catch(e){}
              }
            }, 300);
          } else {
            updateVoiceUI();
          }
        };
        return rec;
      } catch (e) {
        console.warn("Error initializing SpeechRecognition:", e);
        return null;
      }
    }

    function updateVoiceUI() {
      const btn1 = document.getElementById("voice-btn");
      const lbl1 = document.getElementById("voice-label");
      const icon1 = document.getElementById("voice-icon");

      const btn2 = document.getElementById("input-voice-btn");
      const lbl2 = document.getElementById("input-voice-label");
      const icon2 = document.getElementById("input-voice-icon");

      const buttons = [
        { btn: btn1, lbl: lbl1, icon: icon1, baseClass: "action-btn" },
        { btn: btn2, lbl: lbl2, icon: icon2, baseClass: "action-btn voice-mic-btn" }
      ];

      buttons.forEach(item => {
        if (!item.btn) return;
        if (voiceActive) {
          if (isSpeaking) {
            item.btn.className = item.baseClass + " speaking";
            if (item.lbl) item.lbl.textContent = "Voice: SPEAKING";
            if (item.icon) item.icon.textContent = "🔊";
            item.btn.setAttribute("title", "Voice mode is ACTIVE & agent is speaking. Click to turn OFF.");
          } else {
            item.btn.className = item.baseClass + " active-voice";
            if (item.lbl) item.lbl.textContent = "Voice: ON (Listening...)";
            if (item.icon) item.icon.textContent = "🔴";
            item.btn.setAttribute("title", "Voice mode is ACTIVE (Listening to microphone). Speak your instruction now, or click to turn OFF.");
          }
        } else {
          item.btn.className = item.baseClass;
          if (item.lbl) item.lbl.textContent = "Voice: OFF";
          if (item.icon) item.icon.textContent = "🎙️";
          item.btn.setAttribute("title", "Voice is OFF. Click to TURN ON Voice Mode (Microphone & Audio output).");
        }
      });
    }

    function toggleHandsFreeVoice() {
      const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
      const synth = window.speechSynthesis;

      if (!voiceActive) {
        // Request microphone permission and activate
        if (!SpeechRec && !synth) {
          alert("Speech API is not supported in this browser. Please use Chrome, Edge, Safari, or another WebSpeech-compatible browser.");
          voiceActive = false;
          updateVoiceUI();
          return;
        }

        voiceActive = true;
        updateVoiceUI();

        if (!recognition && SpeechRec) {
          recognition = initSpeechRecognition();
        }

        if (recognition && !isRecognizing) {
          try {
            recognition.start();
          } catch(e) {
            console.log("Recognition start notice:", e);
          }
        }

        // Brief voice feedback
        if (synth) {
          try {
            synth.cancel();
            const greeting = new SpeechSynthesisUtterance("Voice mode enabled. I am listening.");
            greeting.rate = 1.05;
            greeting.onstart = function() {
              isSpeaking = true;
              updateVoiceUI();
            };
            greeting.onend = function() {
              isSpeaking = false;
              updateVoiceUI();
              if (voiceActive && recognition && !isRecognizing) {
                try { recognition.start(); } catch(err){}
              }
            };
            isSpeaking = true;
            synth.speak(greeting);
          } catch(e) {}
        }
      } else {
        // Turn OFF Voice
        voiceActive = false;
        if (recognition) {
          try {
            recognition.abort ? recognition.abort() : recognition.stop();
          } catch(e){}
        }
        isRecognizing = false;
        if (synth) {
          try {
            synth.cancel();
          } catch(e){}
          isSpeaking = false;
        }
        const taskInput = document.getElementById("task-input");
        if (taskInput) {
          taskInput.placeholder = "Instruct Octopussy agent... (e.g., 'Analyze the attached image' or 'Summarize text file')";
        }
        updateVoiceUI();
      }
    }

    function speakText(text) {
      if (!voiceActive || !window.speechSynthesis) return;
      isSpeaking = true;
      updateVoiceUI();

      if (recognition && isRecognizing) {
        try { recognition.stop(); } catch(e){}
      }

      window.speechSynthesis.cancel();
      const cleanText = (text || "").replace(/[*#_`~]/g, "").replace(/\[.*?\]/g, "");
      const utterance = new SpeechSynthesisUtterance(cleanText);
      utterance.rate = 1.05;
      utterance.onend = function() {
        isSpeaking = false;
        updateVoiceUI();
        if (voiceActive && recognition) {
          try { recognition.start(); } catch(e){}
        }
      };
      utterance.onerror = function() {
        isSpeaking = false;
        updateVoiceUI();
        if (voiceActive && recognition) {
          try { recognition.start(); } catch(e){}
        }
      };
      window.speechSynthesis.speak(utterance);
    }

    // Keyboard shortcut: Command+L or Ctrl+L opens Session LLM Modal
    window.addEventListener('keydown', function(e) {
      if ((e.metaKey || e.ctrlKey) && (e.key === 'l' || e.key === 'L')) {
        e.preventDefault();
        openLlmModal();
      }
    });

    const LLM_PRESETS = {
      'openrouter': { key: true, url: 'https://openrouter.ai/api/v1', model: 'openai/gpt-5.4-mini' },
      'ollama': { key: false, url: 'http://localhost:11434', model: 'gemma4:12b' },
      'lmstudio': { key: false, url: 'http://localhost:1234/v1', model: 'local-model' },
      'llamacpp': { key: false, url: 'http://localhost:8080/v1', model: 'default' },
      'mlx': { key: false, url: 'http://localhost:8080/v1', model: 'mlx-community/Llama-3.2-3B-Instruct-4bit' },
      'openai': { key: true, url: 'https://api.openai.com/v1', model: 'gpt-6-luna' },
      'anthropic': { key: true, url: 'https://api.anthropic.com/v1', model: 'claude-sonnet-5-6' },
      'generic_anthropic': { key: true, url: 'https://my-anthropic-proxy.corp.internal/v1', model: 'claude-sonnet-5-6' },
      'generic_openai': { key: false, url: 'https://my-custom-llm.corp.internal/v1', model: 'custom-model' },
      'groq': { key: true, url: 'https://api.groq.com/openai/v1', model: 'openai/gpt-oss-120b' },
      'gemini': { key: true, url: 'https://generativelanguage.googleapis.com/v1beta/openai', model: 'gemini-3.8-flash' },
      'azure': { key: true, url: 'https://YOUR-RESOURCE.openai.azure.com/openai/deployments/YOUR-DEPLOYMENT', model: 'YOUR-DEPLOYMENT' },
      'aws': { key: true, url: 'https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1', model: 'openai.gpt-oss-120b-1:0' }
    };

    function openLlmModal() {
      const modal = document.getElementById('llm-modal');
      modal.style.setProperty('display', 'flex', 'important');
      modal.style.setProperty('pointer-events', 'auto', 'important');
      const sess = sessionsCache.find(s => s.session_id === currentSessionId);
      
      const provSelect = document.getElementById('modal-provider');
      const modelInput = document.getElementById('modal-model');
      const fallbackProvSelect = document.getElementById('modal-fallback-provider');
      const fallbackModelInput = document.getElementById('modal-fallback-model');

      if (sess && sess.is_custom_llm) {
        if (provSelect) provSelect.value = sess.llm_provider || 'openrouter';
        if (modelInput) modelInput.value = sess.llm_model || 'openai/gpt-5.4-mini';
        if (fallbackProvSelect) fallbackProvSelect.value = sess.fallback_provider || 'ollama';
        if (fallbackModelInput) fallbackModelInput.value = sess.fallback_model || 'gemma4:12b';
      } else {
        if (provSelect) provSelect.value = 'openrouter';
        if (modelInput && !modelInput.value) modelInput.value = 'openai/gpt-5.4-mini';
        if (fallbackProvSelect) fallbackProvSelect.value = 'ollama';
        if (fallbackModelInput && !fallbackModelInput.value) fallbackModelInput.value = 'gemma4:12b';
      }
      onModalProviderChanged();
      onModalFallbackProviderChanged();
    }

    function closeLlmModal() {
      const modal = document.getElementById('llm-modal');
      modal.style.setProperty('display', 'none', 'important');
      modal.style.setProperty('pointer-events', 'none', 'important');
    }

    function onModalProviderChanged() {
      const provSelect = document.getElementById('modal-provider');
      if (!provSelect) return;
      const prov = provSelect.value;
      const keyField = document.getElementById('modal-api-key-field');
      const urlInput = document.getElementById('modal-base-url');
      const modelInput = document.getElementById('modal-model');

      const p = LLM_PRESETS[prov] || { key: true, url: '', model: '' };
      if (keyField) keyField.style.display = p.key ? 'flex' : 'none';
      if (urlInput) urlInput.placeholder = p.url;
      if (modelInput && (!modelInput.value || Object.values(LLM_PRESETS).some(x => x.model === modelInput.value))) {
        modelInput.value = p.model;
      }
    }

    function onModalFallbackProviderChanged() {
      const fbSelect = document.getElementById('modal-fallback-provider');
      if (!fbSelect) return;
      const prov = fbSelect.value;
      const fbUrlInput = document.getElementById('modal-fallback-base-url');
      const fbModelInput = document.getElementById('modal-fallback-model');

      const p = LLM_PRESETS[prov] || { key: false, url: '', model: '' };
      if (fbUrlInput) fbUrlInput.placeholder = p.url;
      if (fbModelInput && (!fbModelInput.value || Object.values(LLM_PRESETS).some(x => x.model === fbModelInput.value))) {
        fbModelInput.value = p.model;
      }
    }

    async function saveSessionLlm() {
      const scope = (document.getElementById('modal-llm-scope') ? document.getElementById('modal-llm-scope').value : 'session');
      const provider = document.getElementById('modal-provider').value;
      const model = document.getElementById('modal-model').value.trim() || 'openai/gpt-5.4-mini';
      const apiKey = document.getElementById('modal-api-key').value.trim();
      const baseUrl = document.getElementById('modal-base-url').value.trim();

      const fallbackProvider = document.getElementById('modal-fallback-provider').value;
      const fallbackModel = document.getElementById('modal-fallback-model').value.trim() || 'gemma4:12b';
      const fallbackBaseUrl = document.getElementById('modal-fallback-base-url').value.trim();

      const llmConfig = {
        provider: provider,
        model: model,
        fallback_provider: fallbackProvider,
        fallback_model: fallbackModel
      };
      if (apiKey) llmConfig.api_key = apiKey;
      if (baseUrl) llmConfig.base_url = baseUrl;
      if (fallbackBaseUrl) llmConfig.fallback_base_url = fallbackBaseUrl;

      try {
        await fetch('/api/llm/configure', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            scope: scope,
            session_id: currentSessionId,
            llm: llmConfig
          })
        });
        closeLlmModal();
        await loadSessions();
        await loadStatus();
      } catch (e) {
        alert('Failed to configure LLM: ' + e.message);
      }
    }

    // Task Scheduler UI
    async function openSchedulerModal() {
      const modal = document.getElementById('scheduler-modal');
      modal.style.setProperty('display', 'flex', 'important');
      modal.style.setProperty('pointer-events', 'auto', 'important');
      updateSchedulerForm();
      await loadSchedulerTasks();
    }
    function closeSchedulerModal() {
      const modal = document.getElementById('scheduler-modal');
      modal.style.setProperty('display', 'none', 'important');
      modal.style.setProperty('pointer-events', 'none', 'important');
    }

    function fmtTime(ts) {
      if (!ts) return '—';
      const d = new Date(ts * 1000);
      return d.toLocaleString([], { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
    }

    function updateSchedulerForm() {
      const kind = document.getElementById('sched-kind').value;
      const type = document.getElementById('sched-type').value;
      document.getElementById('sched-interval-box').style.display = kind === 'interval' ? 'inline' : 'none';
      document.getElementById('sched-once-box').style.display = kind === 'once' ? 'inline' : 'none';
      document.getElementById('sched-daily-box').style.display = kind === 'daily' ? 'inline' : 'none';
      document.getElementById('sched-days-box').style.display = kind === 'daily' ? 'flex' : 'none';
      document.getElementById('sched-desc-row').style.display = type === 'agent_task' ? 'flex' : 'none';
    }

    let schedulerOpenHistory = null;

    async function loadSchedulerTasks() {
      try {
        const res = await fetch('/api/scheduler');
        const data = await res.json();
        const list = document.getElementById('scheduler-task-list');
        list.innerHTML = '';
        if (!data.tasks || data.tasks.length === 0) {
          list.innerHTML = '<div style="font-size:0.75rem; color:var(--text-muted);">No scheduled tasks.</div>';
          return;
        }
        data.tasks.forEach(t => {
          const div = document.createElement('div');
          div.style.cssText = "background: rgba(15,23,42,0.8); border: 1px solid var(--border); border-radius: 8px; padding: 10px; font-size: 0.78rem; display: flex; justify-content: space-between; align-items: flex-start; gap: 8px;";
          const color = t.last_status === 'success' ? 'var(--accent-emerald)' : (t.last_status === 'failed' ? '#f87171' : 'var(--accent-amber)');
          const desc = t.description ? `<div style="margin-top:3px;">${escapeHtml(t.description)}</div>` : '';
          const last = t.last_result ? `<div style="margin-top:3px; color:var(--text-muted); white-space:pre-wrap;">Last result: ${escapeHtml(t.last_result.slice(0, 200))}${t.last_result.length > 200 ? '…' : ''}</div>` : '';
          div.innerHTML = `
            <div style="min-width:0;">
              <b>${escapeHtml(t.name)}</b> <span class="stat-badge">${escapeHtml(t.action_type)}</span>${t.enabled ? '' : (t.trigger_type === 'once' && t.run_count > 0 ? ' <span class="stat-badge">done</span>' : ' <span class="stat-badge">paused</span>')}
              ${desc}
              <div style="color:var(--text-muted); font-size: 0.72rem; margin-top:3px;">
                ${escapeHtml(t.schedule || '')} • Next run: ${t.next_run ? fmtTime(t.next_run) : '—'} • Last run: ${fmtTime(t.last_run)}<br>
                Status: <span style="color:${color}">${escapeHtml(t.last_status)}</span> (Runs: ${t.run_count})
              </div>
              ${last}
            </div>
            <div style="display:flex; gap:6px; flex-shrink:0;">
              <button class="action-btn" data-act="run">Run Now</button>
              <button class="action-btn" data-act="history">History</button>
              <button class="action-btn" data-act="toggle">${t.enabled ? 'Pause' : 'Resume'}</button>
              <button class="action-btn" data-act="delete" title="Delete">✕</button>
            </div>
          `;
          div.querySelector('[data-act="run"]').onclick = () => runTaskNow(t.id);
          div.querySelector('[data-act="history"]').onclick = () => showTaskHistory(t.id, t.name);
          div.querySelector('[data-act="toggle"]').onclick = () => toggleTask(t.id, !t.enabled);
          div.querySelector('[data-act="delete"]').onclick = () => deleteTask(t.id);
          list.appendChild(div);
        });
      } catch(e) {
        console.error("Scheduler fetch error", e);
      }
    }

    async function createScheduledTask() {
      const err = document.getElementById('sched-error');
      err.textContent = '';
      const name = document.getElementById('sched-name').value.trim();
      const actionType = document.getElementById('sched-type').value;
      const description = document.getElementById('sched-desc').value.trim();
      const kind = document.getElementById('sched-kind').value;
      if (!name) { err.textContent = 'Please enter a task name.'; return; }
      if (actionType === 'agent_task' && !description) { err.textContent = 'Please describe what the agent should do.'; return; }
      const body = { task_id: 'task_' + Date.now().toString(36), name, action_type: actionType, trigger_type: kind };
      if (actionType === 'agent_task') body.description = description;
      if (kind === 'interval') {
        body.interval_seconds = parseFloat(document.getElementById('sched-interval').value) || 60;
      } else if (kind === 'once') {
        const at = document.getElementById('sched-at').value;   // "YYYY-MM-DDTHH:MM" local time
        if (!at) { err.textContent = 'Please choose date and time.'; return; }
        body.execute_at = new Date(at).getTime() / 1000;         // browser time zone -> epoch
        if (body.execute_at < Date.now() / 1000) { err.textContent = 'That time is in the past.'; return; }
      } else if (kind === 'daily') {
        body.time_of_day = document.getElementById('sched-time').value || '08:00';
        body.weekdays = Array.from(document.querySelectorAll('.sched-day:checked')).map(c => parseInt(c.value, 10));
      }
      const res = await fetch('/api/scheduler', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) { err.textContent = data.error || ('Error ' + res.status); return; }
      document.getElementById('sched-name').value = '';
      document.getElementById('sched-desc').value = '';
      await loadSchedulerTasks();
    }

    async function runTaskNow(taskId) {
      await fetch('/api/scheduler/run_now', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: taskId, background: true })
      });
      await loadSchedulerTasks();
      // Agent runs take a while: refresh until the run shows up.
      let tries = 0;
      const timer = setInterval(async () => {
        tries += 1;
        await loadSchedulerTasks();
        if (schedulerOpenHistory === taskId) await showTaskHistory(taskId);
        if (tries >= 60) clearInterval(timer);
        const res = await fetch('/api/scheduler').then(r => r.json()).catch(() => null);
        const t = res && res.tasks ? res.tasks.find(x => x.id === taskId) : null;
        if (!t || t.last_status !== 'running') { if (tries > 1) clearInterval(timer); }
      }, 5000);
    }

    async function toggleTask(taskId, enabled) {
      await fetch('/api/scheduler/toggle', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: taskId, enabled })
      });
      await loadSchedulerTasks();
    }

    async function deleteTask(taskId) {
      await fetch('/api/scheduler/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_id: taskId })
      });
      if (schedulerOpenHistory === taskId) closeTaskHistory();
      await loadSchedulerTasks();
    }

    async function showTaskHistory(taskId, name) {
      schedulerOpenHistory = taskId;
      const box = document.getElementById('sched-history-box');
      const list = document.getElementById('sched-history-list');
      if (name) document.getElementById('sched-history-title').textContent = 'Run history: ' + name;
      box.style.display = 'flex';
      const res = await fetch('/api/scheduler/history?task_id=' + encodeURIComponent(taskId) + '&limit=50');
      const data = await res.json().catch(() => ({ history: [] }));
      list.innerHTML = '';
      if (!data.history || data.history.length === 0) {
        list.innerHTML = '<div style="font-size:0.75rem; color:var(--text-muted);">No runs yet.</div>';
        return;
      }
      data.history.forEach(r => {
        const item = document.createElement('details');
        item.style.cssText = "background: rgba(15,23,42,0.8); border: 1px solid var(--border); border-radius: 8px; padding: 8px; font-size: 0.75rem;";
        const color = r.status === 'success' ? 'var(--accent-emerald)' : '#f87171';
        const text = r.error ? ('Error: ' + r.error) : (r.result || '(no output)');
        item.innerHTML = `<summary style="cursor:pointer;">${fmtTime(r.timestamp)} • <span style="color:${color}">${escapeHtml(r.status)}</span> • ${escapeHtml(r.trigger || 'schedule')} • ${r.duration_s != null ? r.duration_s + ' s' : ''}</summary>
          <pre style="white-space: pre-wrap; word-break: break-word; margin: 6px 0 0 0; font-family: inherit;">${escapeHtml(text)}</pre>`;
        list.appendChild(item);
      });
      if (list.firstChild) list.firstChild.open = true;
    }

    function closeTaskHistory() {
      schedulerOpenHistory = null;
      document.getElementById('sched-history-box').style.display = 'none';
    }

    // Adapters UI
    async function openAdaptersModal() {
      const modal = document.getElementById('adapters-modal');
      modal.style.setProperty('display', 'flex', 'important');
      modal.style.setProperty('pointer-events', 'auto', 'important');
      await loadAdapters();
    }
    function closeAdaptersModal() {
      const modal = document.getElementById('adapters-modal');
      modal.style.setProperty('display', 'none', 'important');
      modal.style.setProperty('pointer-events', 'none', 'important');
    }

    async function loadAdapters() {
      try {
        const res = await fetch('/api/adapters');
        const data = await res.json();
        const list = document.getElementById('adapters-list');
        list.innerHTML = '';
        (data.adapters || []).forEach(a => {
          const div = document.createElement('div');
          div.style.cssText = "background: rgba(15,23,42,0.8); border: 1px solid var(--border); border-radius: 8px; padding: 12px; font-size: 0.78rem; display: flex; flex-direction: column; gap: 6px;";
          const isEn = a.enabled;
          div.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <b>${a.name.toUpperCase()} ADAPTER <span class="stat-badge">${a.type}</span></b>
              <button class="action-btn" onclick="toggleAdapter('${a.name}', ${!isEn})">${isEn ? 'DISABLE' : 'ENABLE'}</button>
            </div>
            <div style="color:var(--text-muted); font-size:0.75rem;">${a.description}</div>
            <div style="font-family:ui-monospace, SFMono-Regular, "JetBrains Mono", Menlo, Monaco, Consolas, monospace; font-size:0.7rem; color:var(--accent-cyan);">Probe: ${a.probe ? a.probe.details : 'Ready'}</div>
          `;
          list.appendChild(div);
        });
      } catch(e) {
        console.error("Adapters fetch error", e);
      }
    }

    async function toggleAdapter(name, enable) {
      await fetch('/api/adapters/configure', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ adapter_name: name, enabled: enable })
      });
      await loadAdapters();
    }

    // User management
    async function loadUsers() {
      try {
        const res = await fetch('/api/users');
        const data = await res.json();
        const select = document.getElementById('user-select');
        if (select) {
          const userList = (data && Array.isArray(data.users) && data.users.length > 0) ? data.users : ['default_user'];
          select.innerHTML = '';
          userList.forEach(u => {
            const opt = document.createElement('option');
            opt.value = u;
            opt.textContent = u;
            if (u === currentUserId) opt.selected = true;
            select.appendChild(opt);
          });
        }
      } catch (e) {
        console.warn('Failed to load users, keeping current:', e);
      }
    }

    function onUserChanged() {
      currentUserId = document.getElementById('user-select').value;
      loadSessions();
    }

    async function promptNewUser() {
      const username = prompt("Enter new User identifier (e.g. 'alice', 'bob', 'analyst'):");
      if (username && username.trim()) {
        const u = username.trim();
        await fetch('/api/users', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ user_id: u })
        });
        currentUserId = u;
        await loadUsers();
        await promptNewSession(`Workspace for ${u}`);
      }
    }

    // Sessions management
    async function loadSessions() {
      try {
        const res = await fetch('/api/sessions?user_id=' + encodeURIComponent(currentUserId));
        const data = await res.json();
        sessionsCache = (data && data.sessions && data.sessions.length > 0) ? data.sessions : [];
        
        const list = document.getElementById('session-list');

        if (sessionsCache.length === 0) {
          try {
            const resCreate = await fetch('/api/sessions', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ user_id: currentUserId, title: "Main Session" })
            });
            const created = await resCreate.json();
            if (created && created.session) {
              sessionsCache = [created.session];
              currentSessionId = created.session.session_id;
            }
          } catch (eCreate) {
            console.warn("Session auto-create warning:", eCreate);
          }
        }

        if (sessionsCache.length === 0) {
          sessionsCache = [{
            session_id: 'default',
            user_id: currentUserId,
            title: 'Main Session',
            turns_count: 0,
            llm_provider: 'default',
            llm_model: 'configured',
            is_custom_llm: false
          }];
        }

        if (!sessionsCache.some(s => s.session_id === currentSessionId)) {
          currentSessionId = sessionsCache[0].session_id;
        }

        if (list) {
          list.innerHTML = '';
          sessionsCache.forEach(s => {
            const div = document.createElement('div');
            const isActive = s.session_id === currentSessionId;
            div.className = 'session-item' + (isActive ? ' active' : '');
            div.onclick = (e) => {
              if (e.target.tagName !== 'BUTTON') {
                switchSession(s.session_id);
              }
            };

            const llmTag = s.is_custom_llm ? `⚡ ${s.llm_provider}:${s.llm_model}` : `🌐 default (${s.llm_model})`;
            div.innerHTML = `
              <div class="session-title-wrap">
                <span class="session-title-text">${escapeHtml(s.title)}</span>
                <span class="session-meta-text">${escapeHtml(llmTag)} • ${s.turns_count} turns</span>
              </div>
              ${s.session_id !== 'default' ? `<button class="session-del-btn" onclick="deleteSession('${s.session_id}')" title="Close Session">✕</button>` : ''}
            `;
            list.appendChild(div);
          });
        }

        // Update header badge cleanly without overlap
        const activeSess = sessionsCache.find(s => s.session_id === currentSessionId);
        if (activeSess) {
          const badgeEl = document.getElementById('current-session-badge');
          if (badgeEl) {
            badgeEl.textContent = `User: ${activeSess.user_id} | ${activeSess.title}`;
          }
        }
      } catch (e) {
        console.warn('Failed to load sessions, keeping defaults:', e);
      }
    }

    async function switchSession(sId) {
      currentSessionId = sId;
      await loadSessions();
      try {
        const res = await fetch('/api/sessions/history?session_id=' + encodeURIComponent(sId));
        const data = await res.json();
        const feed = document.getElementById('feed');
        feed.innerHTML = `
          <div class="bubble response bubble-soft">
            <div class="meta-tag emerald">SWITCHED SESSION</div><br>
            Active context window for <b>${data.title || sId}</b> (User: <i>${data.user_id}</i>).
            ${data.is_custom_llm ? `<br><b>Session LLM Override:</b> <code>${data.llm_provider} / ${data.llm_model}</code>` : '<br><b>LLM:</b> Using default provider.'}
          </div>
        `;
        if (Array.isArray(data.turns)) {
          data.turns.forEach(t => {
            const animClass = presentationMode === "sudden" ? "bubble-sudden" : "bubble-soft";
            if (t.role === 'user') {
              feed.innerHTML += `
                <div class="bubble user ${animClass}">
                  <div class="meta-tag cyan">USER INSTRUCTION</div><br>
                  ${t.content}
                </div>
              `;
            } else {
              feed.innerHTML += `
                <div class="bubble response ${animClass}">
                  <div class="meta-tag emerald">OCTOPUSSY</div><br>
                  ${t.content}
                </div>
              `;
            }
          });
        }
        scrollFeedToBottom();
      } catch (e) {
        console.error('Failed to switch session', e);
      }
    }

    async function promptNewSession(defaultTitle) {
      const title = prompt("Enter session title:", defaultTitle || "Analysis Session");
      if (title !== null) {
        await createSessionInternal(title.trim() || "New Session");
      }
    }

    async function createSessionInternal(title) {
      try {
        const res = await fetch('/api/sessions', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            user_id: currentUserId,
            title: title
          })
        });
        const data = await res.json();
        currentSessionId = data.session.session_id;
        await loadSessions();
        await switchSession(currentSessionId);
      } catch (e) {
        alert('Failed to create session: ' + e.message);
      }
    }

    async function deleteSession(sId) {
      if (!confirm("Close and delete this session context?")) return;
      try {
        await fetch('/api/sessions/delete', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ session_id: sId })
        });
        await loadSessions();
      } catch (e) {
        alert('Failed to delete session: ' + e.message);
      }
    }

    async function loadStatus() {
      try {
        const res = await fetch('/api/status');
        const data = await res.json();
        
        const sess = sessionsCache.find(s => s.session_id === currentSessionId);
        const isCustom = sess && sess.is_custom_llm;
        const prov = isCustom ? sess.llm_provider : (data.operational_provider || data.provider);
        const mod = isCustom ? sess.llm_model : (data.operational_model || data.model);

        const badge = document.getElementById('llm-status-badge');
        const providerEl = document.getElementById('llm-provider-name');
        const modelEl = document.getElementById('llm-model-name');
        const modeBadge = document.getElementById('llm-mode-badge');

        if (data.connected) {
          providerEl.textContent = 'Provider: ' + (prov || 'None').toUpperCase();
          modelEl.textContent = mod || 'Configured Model';
          badge.className = 'status-indicator connected';
          badge.textContent = '● ' + (data.status_label || 'ACTIVE');
          if (modeBadge) modeBadge.textContent = isCustom ? 'Custom Session Override' : (data.details || 'Live LLM Endpoint');
        } else {
          // Neither primary nor fallback answers: there is no simulated substitute.
          const label = data.status_label || 'OFFLINE';
          providerEl.textContent = 'Provider: ' + (prov && prov !== 'none' ? prov : (data.provider || 'none')).toUpperCase() + ' (' + label + ')';
          modelEl.textContent = (mod || data.model || 'no model') + ' - tasks fail until a provider answers';
          badge.className = 'status-indicator disconnected';
          badge.textContent = '● ' + label;
          if (modeBadge) modeBadge.textContent = data.details || 'No LLM provider reachable';
        }

        // Update Jev badge if in response
        if (data.jev_enabled !== undefined && window.updateJevUI) {
          window.updateJevUI(data.jev_enabled, data.jev_available !== false);
        }
      } catch (e) {
        console.warn('Status probe error:', e);
        document.getElementById('llm-provider-name').textContent = 'Provider: UNKNOWN';
        document.getElementById('llm-model-name').textContent = 'Status endpoint not reachable';
        const badge = document.getElementById('llm-status-badge');
        badge.className = 'status-indicator disconnected';
        badge.textContent = '● OFFLINE';
      }
    }

    function toggleMultiAgentRuntime() {
      runtimeActive = !runtimeActive;
      const pill = document.getElementById('runtime-status-pill');
      const label = document.getElementById('runtime-status-label');
      if (runtimeActive) {
        pill.className = 'status-pill';
        label.textContent = 'Multi-Agent Runtime: Active';
      } else {
        pill.className = 'status-pill inactive';
        label.textContent = 'Multi-Agent Runtime: Paused';
      }
    }

    // Jev Tri-State: 'enabled', 'bypass', 'unavailable'
    let jevState = 'enabled'; // default

    function updateJevUI(stateOrEnabled, isAvailable = true) {
      if (!isAvailable) {
        jevState = 'unavailable';
      } else if (typeof stateOrEnabled === 'boolean') {
        jevState = stateOrEnabled ? 'enabled' : 'bypass';
      } else if (['enabled', 'bypass', 'unavailable'].includes(stateOrEnabled)) {
        jevState = stateOrEnabled;
      }
      jevActive = (jevState === 'enabled');

      const badge = document.getElementById('jev-badge');
      const mode = document.getElementById('jev-mode-label');
      const card = document.getElementById('jev-card');
      
      if (!badge || !mode) return;

      if (jevState === 'enabled') {
        badge.textContent = 'ENABLED';
        badge.className = 'stat-badge';
        badge.style.backgroundColor = 'rgba(6, 182, 212, 0.2)';
        badge.style.color = 'var(--accent-cyan)';
        badge.style.borderColor = 'var(--accent-cyan)';
        mode.textContent = 'System-1 (<0.15ms Reflex Active)';
        if (card) card.style.opacity = '1';
      } else if (jevState === 'bypass') {
        badge.textContent = 'BYPASS';
        badge.className = 'stat-badge';
        badge.style.backgroundColor = 'rgba(245, 158, 11, 0.2)';
        badge.style.color = 'var(--accent-amber)';
        badge.style.borderColor = 'var(--accent-amber)';
        mode.textContent = 'System-2 Full Agent Path Only (Reflex Bypassed)';
        if (card) card.style.opacity = '0.9';
      } else { // unavailable
        badge.textContent = 'UNAVAILABLE';
        badge.className = 'stat-badge';
        badge.style.backgroundColor = 'rgba(239, 68, 68, 0.2)';
        badge.style.color = 'var(--accent-rose)';
        badge.style.borderColor = 'var(--accent-rose)';
        mode.textContent = 'Jev Subsystem Offline / Disabled';
        if (card) card.style.opacity = '0.6';
      }
    }
    window.updateJevUI = updateJevUI;

    function toggleJev() {
      // Cycle: enabled -> bypass -> unavailable -> enabled
      if (jevState === 'enabled') {
        jevState = 'bypass';
      } else if (jevState === 'bypass') {
        jevState = 'unavailable';
      } else {
        jevState = 'enabled';
      }

      updateJevUI(jevState);

      const isEnabled = (jevState === 'enabled');
      const isAvail = (jevState !== 'unavailable');

      fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          jev_enabled: isEnabled,
          jev_state: jevState,
          jev_available: isAvail
        })
      }).catch(err => console.error('Failed to persist Jev state:', err));
    }

    function quickTask(cmd) {
      document.getElementById('task-input').value = cmd;
      executeTask();
    }

    // Dynamic typewriter typing effect for Soft Scroll mode
    function streamTextIntoElement(elem, text, onComplete) {
      if (presentationMode === "sudden") {
        elem.textContent = text;
        if (onComplete) onComplete();
        return;
      }
      let i = 0;
      elem.textContent = "";
      const speed = Math.max(8, Math.min(25, Math.floor(1500 / Math.max(1, text.length))));
      const timer = setInterval(() => {
        if (i < text.length) {
          elem.textContent += text.charAt(i);
          i++;
          if (i % 6 === 0) scrollFeedToBottom();
        } else {
          clearInterval(timer);
          scrollFeedToBottom();
          if (onComplete) onComplete();
        }
      }, speed);
    }

    
    let currentAttachments = [];

    function onFilesSelected(event) {
      const files = event.target.files;
      if (!files || files.length === 0) return;

      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        const reader = new FileReader();
        const mime = file.type || "application/octet-stream";
        let type = "file";
        if (mime.startsWith("image/")) type = "image";
        else if (mime.startsWith("audio/")) type = "audio";
        else if (mime.startsWith("video/")) type = "video";
        else if (mime.startsWith("text/") || mime.includes("json") || mime.includes("javascript") || mime.includes("xml")) type = "text";

        reader.onload = function(e) {
          const res = e.target.result;
          const att = {
            type: type,
            filename: file.name,
            mime_type: mime,
            data_base64: res
          };
          if (type === "text" && typeof res === "string" && !res.startsWith("data:")) {
            att.text_content = res;
          }
          currentAttachments.push(att);
          renderAttachmentChips();
        };

        if (type === "text") {
          reader.readAsText(file);
        } else {
          reader.readAsDataURL(file);
        }
      }
      event.target.value = "";
    }

    function removeAttachment(index) {
      currentAttachments.splice(index, 1);
      renderAttachmentChips();
    }

    function renderAttachmentChips() {
      const bar = document.getElementById("attachment-preview-bar");
      const chips = document.getElementById("attachment-chips");
      if (!bar || !chips) return;

      if (currentAttachments.length === 0) {
        bar.style.display = "none";
        chips.innerHTML = "";
        return;
      }

      bar.style.display = "flex";
      chips.innerHTML = currentAttachments.map((a, idx) => `
        <span style="display:inline-flex; align-items:center; background:rgba(0,240,255,0.1); border:1px solid rgba(0,240,255,0.3); border-radius:4px; padding:2px 8px; font-size:0.75rem; color:var(--accent-cyan); gap:6px;">
          <span>${a.type === 'image' ? '🖼️' : a.type === 'audio' ? '🎵' : a.type === 'video' ? '🎬' : '📄'} ${escapeHtml(a.filename)}</span>
          <span style="cursor:pointer; color:var(--text-muted); font-weight:bold;" onclick="removeAttachment(${idx})">✕</span>
        </span>
      `).join("");
    }
    window.onFilesSelected = onFilesSelected;
    window.removeAttachment = removeAttachment;

    async function executeTask() {
      const input = document.getElementById('task-input');
      const task = input.value.trim();
      if (!task) return;

      if (!runtimeActive) {
        alert('Multi-Agent Runtime is currently paused. Click the status button on the left to resume.');
        return;
      }

      input.value = '';
      const submittedAttachments = [...currentAttachments];
      currentAttachments = [];
      renderAttachmentChips();

      const feed = document.getElementById('feed');
      const animClass = presentationMode === "sudden" ? "bubble-sudden" : "bubble-soft";

      let attBadges = "";
      if (submittedAttachments.length > 0) {
        attBadges = `<div style="margin-top:6px; display:flex; gap:6px; flex-wrap:wrap;">` + submittedAttachments.map(a => `
          <span style="background:rgba(255,255,255,0.1); border:1px solid rgba(255,255,255,0.2); border-radius:4px; padding:2px 6px; font-size:0.7rem; color:var(--accent-cyan);">
            ${a.type === 'image' ? '🖼️' : a.type === 'audio' ? '🎵' : a.type === 'video' ? '🎬' : '📄'} ${escapeHtml(a.filename)}
          </span>
        `).join("") + `</div>`;
      }

      // 1. Render User Bubble immediately
      feed.innerHTML += `
        <div class="bubble user ${animClass}">
          <div class="meta-tag cyan">USER INSTRUCTION</div><br>
          <b>Task:</b> ${escapeHtml(task)}
          ${attBadges}
        </div>
      `;
      scrollFeedToBottom(true);

      const sendBtn = document.getElementById('send-btn');
      sendBtn.disabled = true;

      // 2. Render Thought Bubble and Response Placeholder Bubble immediately
      const thoughtId = "thought_" + Date.now();
      const respId = "resp_" + Date.now();
      const metaTagId = "meta_" + Date.now();

      feed.innerHTML += `
        <div id="${thoughtId}" class="bubble thought ${animClass}">
          <div class="meta-tag purple">REASONING & ROUTING <span style="font-size:0.65rem; color:var(--accent-purple); margin-left:6px; animation:pulse 1.2s infinite;">● RESOLVING</span></div><br>
          <div class="thought-content">Routing instruction through multi-agent blackboard...</div>
        </div>
        <div class="bubble response ${animClass}">
          <div id="${metaTagId}" class="meta-tag emerald">OCTOPUSSY AGENT RESPONSE <span style="font-size:0.65rem; color:var(--accent-cyan); margin-left:6px; animation:pulse 1.2s infinite;">● STREAMING</span></div><br>
          <div id="${respId}" style="white-space: pre-wrap;"></div>
        </div>
      `;
      scrollFeedToBottom(true);

      const targetDiv = document.getElementById(respId);
      const thoughtDiv = document.getElementById(thoughtId);
      const metaTagDiv = document.getElementById(metaTagId);

      try {
        const res = await fetch('/api/execute', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Accept': 'text/event-stream'
          },
          body: JSON.stringify({
            task: task,
            attachments: submittedAttachments,
            session_id: currentSessionId,
            user_id: currentUserId,
            stream: true
          })
        });

        if (!res.ok) throw new Error('HTTP ' + res.status + ' (' + res.statusText + ')');

        const reader = res.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        let fullOutput = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const parts = buffer.split(String.fromCharCode(10) + String.fromCharCode(10));
          buffer = parts.pop();

          for (const block of parts) {
            if (!block.trim()) continue;
            let eventType = "message";
            let dataStr = "";

            const lines = block.split(String.fromCharCode(10));
            for (const line of lines) {
              if (line.startsWith("event: ")) {
                eventType = line.slice(7).trim();
              } else if (line.startsWith("data: ")) {
                dataStr = line.slice(6);
              }
            }

            if (!dataStr) continue;
            let parsed;
            try { parsed = JSON.parse(dataStr); } catch(err) { continue; }

            if (eventType === "step") {
              const phase = escapeHtml(parsed.phase || '');
              const detail = escapeHtml(String(parsed.detail || '').slice(0, 600));
              thoughtDiv.innerHTML += `<br>• <code>${phase}</code> ${detail}`;
              scrollFeedToBottom(true);
            } else if (eventType === "metadata") {
              thoughtDiv.innerHTML = `
                <div class="meta-tag purple">REASONING & ROUTING (${parsed.latency_ms || 0}ms)</div><br>
                • Action: <code>${escapeHtml(parsed.action || 'agent_execution')}</code><br>
                • Jev: <code>${escapeHtml(parsed.reflex_action || 'none')}${(typeof parsed.confidence === 'number') ? ' (' + parsed.confidence.toFixed(2) + ')' : ''}</code><br>
                • Model: <code>${escapeHtml(parsed.llm_provider || 'default')}</code><br>
                • Trace: ${escapeHtml(parsed.reasoning || 'Executing plan')}
              `;
              scrollFeedToBottom(true);
            } else if (eventType === "token") {
              const token = parsed.token || "";
              fullOutput += token;
              if (presentationMode === "sudden") {
                // Buffer in memory for instant reveal on done
              } else {
                // Live streaming: append token the exact microsecond it arrives!
                targetDiv.textContent += token;
                scrollFeedToBottom(true);
              }
            } else if (eventType === "done") {
              const latencyText = parsed.latency_ms ? ` (${parsed.latency_ms}ms)` : '';
              metaTagDiv.innerHTML = `OCTOPUSSY AGENT RESPONSE <span style="font-size:0.65rem; color:var(--accent-emerald); margin-left:6px;">✓ COMPLETE${latencyText}</span>`;
              if (presentationMode === "sudden") {
                targetDiv.textContent = parsed.output || fullOutput;
                scrollFeedToBottom(true);
              }
              speakText(parsed.output || fullOutput);
            } else if (eventType === "error") {
              metaTagDiv.innerHTML = `OCTOPUSSY AGENT RESPONSE <span style="font-size:0.65rem; color:var(--red); margin-left:6px;">✗ FAILED</span>`;
              targetDiv.innerHTML += `<div style="color:var(--red); margin-top:8px;">[Error: ${escapeHtml(parsed.error)}]</div>`;
            }
          }
        }

        await loadSessions();
      } catch (e) {
        metaTagDiv.innerHTML = `OCTOPUSSY AGENT RESPONSE <span style="font-size:0.65rem; color:var(--red); margin-left:6px;">✗ FAILED</span>`;
        targetDiv.innerHTML = `<span style="color:var(--red);">Failed to contact agent runtime backend: ${escapeHtml(e.message)}</span>`;
      } finally {
        sendBtn.disabled = false;
        scrollFeedToBottom();
      }
    }

    async function runDiagnostics() {
      const feed = document.getElementById('feed');
      const animClass = presentationMode === "sudden" ? "bubble-sudden" : "bubble-soft";
      feed.innerHTML += `<div class="bubble thought ${animClass}"><div class="meta-tag purple">DIAGNOSTIC</div>Running Octopussy Doctor check...</div>`;
      scrollFeedToBottom();
      try {
        const res = await fetch('/api/diagnose');
        if (!res.ok) throw new Error('HTTP ' + res.status + ' (' + res.statusText + ')');
        const report = await res.json();
        const overallStatus = String(report.overall_status || report.status || 'HEALTHY').toUpperCase();
        
        let items = [];
        if (Array.isArray(report.diagnostics)) items = report.diagnostics;
        else if (Array.isArray(report.checks)) items = report.checks;
        else if (Array.isArray(report)) items = report;

        let checksHtml = '';
        if (items.length > 0) {
          checksHtml = items.map(function(c) {
            const comp = c.component || c.name || c.check || 'Subsystem';
            const stat = c.status || 'OK';
            const isGood = (stat === 'HEALTHY' || stat === 'PASS' || stat === 'REPAIRED' || stat === 'OK');
            const color = isGood ? 'var(--accent-emerald)' : 'var(--accent-amber)';
            const det = c.details || c.detail || 'verified';
            return '• <b>' + comp + ':</b> <span style="color: ' + color + '">' + stat + '</span> <span style="color: var(--text-muted); font-size: 0.78rem;">(' + det + ')</span>';
          }).join('<br>');
        } else {
          checksHtml = 'All core subsystems operational.';
        }

        let repairsList = [];
        if (Array.isArray(report.repairs_executed)) repairsList = report.repairs_executed;
        else if (Array.isArray(report.repairs)) repairsList = report.repairs;
        const repairsHtml = repairsList.length ? repairsList.join(', ') : 'None required (system stable)';

        feed.innerHTML += `
          <div class="bubble response ${animClass}">
            <div class="meta-tag emerald">DIAGNOSIS COMPLETE</div><br>
            <b>Overall Health:</b> <span style="color: ${overallStatus === 'HEALTHY' ? 'var(--accent-emerald)' : 'var(--accent-amber)'}">${overallStatus}</span><br><br>
            <b>System Verification:</b><br>
            ${checksHtml}<br><br>
            <b>Autonomous Repairs:</b> ${repairsHtml}
          </div>
        `;
      } catch (e) {
        feed.innerHTML += `<div class="bubble ${animClass}" style="border-left-color: var(--red);"><div class="meta-tag" style="color: var(--red);">DIAGNOSTICS ERROR</div><br>Diagnostics failed: ${e.message}</div>`;
      }
      scrollFeedToBottom();
    }

    function clearFeed() {
      document.getElementById('feed').innerHTML = '';
    }

    // Explicitly bind all UI actions to window scope
    window.executeTask = executeTask;
    window.openLlmModal = openLlmModal;
    window.closeLlmModal = closeLlmModal;
    
    // ==========================================
    // Agent Tool Restriction & Permission Panel
    // ==========================================
    let cachedToolsList = [];

    async function openToolsModal() {
      const modal = document.getElementById("tools-modal");
      if (!modal) return;
      modal.style.setProperty("display", "flex", "important");
      modal.style.setProperty("pointer-events", "auto", "important");
      loadToolsList();
    }

    function closeToolsModal() {
      const modal = document.getElementById("tools-modal");
      if (!modal) return;
      modal.style.setProperty("display", "none", "important");
      modal.style.setProperty("pointer-events", "none", "important");
    }

    let toolFilterKeyword = "";

    async function loadToolsList() {
      const container = document.getElementById("tools-list");
      const statusMsg = document.getElementById("tools-status-msg");
      if (!container) return;
      container.innerHTML = '<div style="color:var(--text-muted); font-size:0.8rem; padding: 12px; text-align: center;">Loading registered agent tools...</div>';

      try {
        const resp = await fetch("/api/tools");
        const data = await resp.json();
        cachedToolsList = data.tools || [];
        const searchInput = document.getElementById("tool-search-input");
        if (searchInput) {
          toolFilterKeyword = searchInput.value.trim().toLowerCase();
        } else {
          toolFilterKeyword = "";
        }
        renderToolsList();
      } catch (e) {
        container.innerHTML = '<div style="color:var(--red); font-size:0.8rem; padding: 12px;">Failed to load tools: ' + escapeHtml(e.message) + '</div>';
      }
    }

    function updateToolsBadge() {
      const badge = document.getElementById("tools-counter-badge");
      if (!badge) return;
      const total = cachedToolsList.length;
      const enabled = cachedToolsList.filter(t => t.enabled).length;
      const disabled = total - enabled;
      badge.textContent = `Total: ${total} tools | Enabled: ${enabled} | Restricted: ${disabled}`;
    }

    function renderToolsList() {
      const container = document.getElementById("tools-list");
      if (!container) return;
      updateToolsBadge();

      if (!cachedToolsList.length) {
        container.innerHTML = '<div style="color:var(--text-muted); font-size:0.8rem; padding: 12px; text-align: center;">No tools registered.</div>';
        return;
      }

      const filtered = toolFilterKeyword ? cachedToolsList.filter(t => {
        const nameMatch = (t.name || "").toLowerCase().includes(toolFilterKeyword);
        const descMatch = (t.description || "").toLowerCase().includes(toolFilterKeyword);
        return nameMatch || descMatch;
      }) : cachedToolsList;

      if (!filtered.length) {
        container.innerHTML = `<div style="color:var(--text-muted); font-size:0.8rem; padding: 16px; text-align: center;">No tools matching "<strong>${escapeHtml(toolFilterKeyword)}</strong>".</div>`;
        return;
      }

      container.innerHTML = filtered.map(t => {
        const isChecked = t.enabled ? 'checked' : '';
        const badgeColor = t.name.startsWith('web') ? 'var(--accent-cyan)' : t.name.startsWith('shell') ? 'var(--red)' : t.name.startsWith('wiki') ? 'var(--accent-purple)' : t.name.startsWith('code') ? '#fbbf24' : 'var(--text-muted)';
        const categoryBadge = t.name.startsWith('web') ? '🌐 Network' : t.name.startsWith('shell') ? '⚡ System' : t.name.startsWith('code') ? '📦 Sandbox' : t.name.startsWith('file') ? '📁 Storage' : t.name.startsWith('wiki') ? '🧠 Knowledge' : '⚙️ Core';
        
        return `
          <div class="tool-perm-item" id="item-tool-${escapeHtml(t.name)}" style="display:flex; align-items:flex-start; gap:10px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08); border-radius:6px; padding:10px 12px; transition: all 0.2s ease;">
            <input type="checkbox" id="tool-chk-${escapeHtml(t.name)}" ${isChecked} onchange="toggleToolLocally('${escapeHtml(t.name)}', this.checked)" style="margin-top:3px; accent-color:var(--accent-cyan); width:16px; height:16px; cursor:pointer;">
            <div style="flex:1;">
              <div style="display:flex; align-items:center; gap:6px;">
                <span style="font-size:0.83rem; font-weight:700; color:${badgeColor}; font-family:monospace;">${escapeHtml(t.name)}</span>
                <span style="font-size:0.65rem; padding:1px 6px; border-radius:3px; background:rgba(255,255,255,0.08); color:var(--text-muted);">${categoryBadge}</span>
                <span style="margin-left:auto; font-size:0.7rem; color:${t.enabled ? 'var(--accent-cyan)' : 'var(--red)'}; font-weight:600;">${t.enabled ? 'ALLOWED' : 'BLOCKED'}</span>
              </div>
              <div style="font-size:0.74rem; color:var(--text-muted); margin-top:3px; line-height:1.35;">
                ${escapeHtml(t.description || 'Autonomous agent tool')}
              </div>
            </div>
          </div>
        `;
      }).join("");
    }

    function toggleToolLocally(name, isEnabled) {
      const item = cachedToolsList.find(t => t.name === name);
      if (item) {
        item.enabled = isEnabled;
        updateToolsBadge();
        const toolEl = document.getElementById("item-tool-" + name);
        if (toolEl) {
          const statusText = toolEl.querySelector("span[style*='margin-left:auto']");
          if (statusText) {
            statusText.textContent = isEnabled ? 'ALLOWED' : 'BLOCKED';
            statusText.style.color = isEnabled ? 'var(--accent-cyan)' : 'var(--red)';
          }
        }
      }
    }

    function setAllTools(enableState) {
      cachedToolsList.forEach(t => t.enabled = enableState);
      renderToolsList();
    }

    function filterToolsList(keyword) {
      toolFilterKeyword = (keyword || "").trim().toLowerCase();
      renderToolsList();
    }

    function scrollToolsList(direction) {
      const container = document.getElementById("tools-list");
      if (!container) return;
      const scrollStep = 180;
      if (direction === "top") {
        container.scrollTo({ top: 0, behavior: "smooth" });
      } else if (direction === "bottom") {
        container.scrollTo({ top: container.scrollHeight, behavior: "smooth" });
      } else if (direction === "up") {
        container.scrollBy({ top: -scrollStep, behavior: "smooth" });
      } else if (direction === "down") {
        container.scrollBy({ top: scrollStep, behavior: "smooth" });
      }
    }

    async function saveToolPermissions() {
      const statusMsg = document.getElementById("tools-status-msg");
      const disabled = cachedToolsList.filter(t => !t.enabled).map(t => t.name);
      if (statusMsg) statusMsg.textContent = "Saving...";

      try {
        const resp = await fetch("/api/tools/permissions", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ disabled: disabled })
        });
        const res = await resp.json();
        if (statusMsg) {
          statusMsg.textContent = "✓ Policy saved (" + disabled.length + " restricted)";
          setTimeout(() => { if (statusMsg) statusMsg.textContent = ""; }, 2500);
        }
      } catch (err) {
        if (statusMsg) statusMsg.textContent = "Error: " + err.message;
      }
    }

    window.openToolsModal = openToolsModal;
    window.closeToolsModal = closeToolsModal;
    window.setAllTools = setAllTools;
    window.filterToolsList = filterToolsList;
    window.scrollToolsList = scrollToolsList;
    window.toggleToolLocally = toggleToolLocally;
    window.saveToolPermissions = saveToolPermissions;

    window.openSchedulerModal = openSchedulerModal;
    window.closeSchedulerModal = closeSchedulerModal;
    window.updateSchedulerForm = updateSchedulerForm;
    window.createScheduledTask = createScheduledTask;
    window.closeTaskHistory = closeTaskHistory;
    window.openAdaptersModal = openAdaptersModal;
    window.closeAdaptersModal = closeAdaptersModal;
    window.clearFeed = clearFeed;
    window.runDiagnostics = runDiagnostics;
    window.toggleHandsFreeVoice = toggleHandsFreeVoice;
    window.toggleMultiAgentRuntime = toggleMultiAgentRuntime;
    window.toggleJev = toggleJev;
    window.quickTask = quickTask;
    window.promptNewSession = promptNewSession;
    window.toggleConcurrentSessionsPanel = toggleConcurrentSessionsPanel;
    window.toggleConcurrentSessionsMode = toggleConcurrentSessionsMode;

    window.promptNewUser = promptNewUser;
    window.switchSession = switchSession;
    window.deleteSession = deleteSession;
    window.saveSessionLlm = saveSessionLlm;
    window.onModalFallbackProviderChanged = onModalFallbackProviderChanged;
    window.scrollFeedToBottom = scrollFeedToBottom;
    window.scrollSidebarToBottom = scrollSidebarToBottom;
    window.scrollSidebarToTop = scrollSidebarToTop;
    window.onPresentationModeChanged = onPresentationModeChanged;
    window.onUserChanged = onUserChanged;
    window.onModalModeChanged = onModalModeChanged;
    window.onModalProviderChanged = onModalProviderChanged;

    // Click outside modal backdrop to dismiss
    ['llm-modal', 'scheduler-modal', 'adapters-modal'].forEach(function(mId) {
      const el = document.getElementById(mId);
      if (el) {
        el.addEventListener('click', function(e) {
          if (e.target === el) {
            el.style.setProperty('display', 'none', 'important');
            el.style.setProperty('pointer-events', 'none', 'important');
          }
        });
      }
    });

    (async function init() {
      try {
        const meRes = await fetch('/api/me');
        if (meRes.ok) {
          const me = await meRes.json();
          if (me.login_required) {
            if (!me.admin) currentUserId = me.user;
            const panel = document.getElementById('login-panel');
            const info = document.getElementById('login-info');
            if (panel) panel.style.display = '';
            if (info) info.textContent = `Signed in: ${me.user} (${me.role})`;
          }
        }
      } catch (e) {
        console.warn("Login info warning:", e);
      }
      try {
        await Promise.allSettled([loadUsers(), loadSessions()]);
      } catch (e) {
        console.warn("Initial load warning:", e);
      }
      try {
        await loadStatus();
      } catch (e) {
        console.warn("Initial status warning:", e);
      }
      setInterval(loadStatus, 15000);
    })();

// Robust dual event binding on DOMContentLoaded
document.addEventListener('DOMContentLoaded', function() {
  console.log('[Octopussy UI] DOMContentLoaded fired, wiring all controls...');
  
  // 1. Task input Enter key
  const taskInp = document.getElementById('task-input');
  if (taskInp) {
    taskInp.addEventListener('keydown', function(e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        executeTask();
      }
    });
  }

  // 2. Send button
  const sendBtn = document.getElementById('send-btn');
  if (sendBtn) {
    sendBtn.addEventListener('click', function(e) {
      e.preventDefault();
      executeTask();
    });
  }

  // 3. User select
  const userSel = document.getElementById('user-select');
  if (userSel) {
    userSel.addEventListener('change', onUserChanged);
  }

  // 4. Presentation select
  const presSel = document.getElementById('presentation-select');
  if (presSel) {
    presSel.addEventListener('change', onPresentationModeChanged);
  }

  // 5. Runtime toggle pill
  const runtimePill = document.getElementById('runtime-status-pill');
  if (runtimePill) {
    runtimePill.addEventListener('click', toggleMultiAgentRuntime);
  }

  // 6. Connection card
  const connCard = document.getElementById('connection-card');
  if (connCard) {
    connCard.addEventListener('click', openLlmModal);
  }

  // 7. Jev card
  const jevCard = document.getElementById('jev-card');
  if (jevCard) {
    jevCard.addEventListener('click', toggleJev);
  }

  // 8. Voice button
  const voiceBtn = document.getElementById('voice-btn');
  if (voiceBtn) {
    voiceBtn.addEventListener('click', toggleHandsFreeVoice);
  }
});
