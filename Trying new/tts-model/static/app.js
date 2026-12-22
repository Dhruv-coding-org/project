const PRESETS = {
  editorial:
    "Clear prose respects the reader's time. When spoken aloud, every pause and cadence reveals whether a sentence was built with care or assembled in haste.",
  technical:
    "Kokoro-82M runs locally on CPU via ONNX Runtime, converting normalized text into phoneme sequences and synthesizing twenty-four kilohertz audio in real time.",
  dialogue:
    "Good afternoon. Before we begin today's briefing, please verify that your local audio output is calibrated and ready for playback.",
};

const state = {
  voices: [],
  currentObjectUrl: null,
  takes: [],
};

const elements = {
  statusDot: document.getElementById("status-dot"),
  statusText: document.getElementById("status-text"),
  scriptInput: document.getElementById("script-input"),
  charCount: document.getElementById("char-count"),
  clearBtn: document.getElementById("clear-btn"),
  synthesizeBtn: document.getElementById("synthesize-btn"),
  synthesizeLabel: document.getElementById("synthesize-label"),
  errorBanner: document.getElementById("error-banner"),
  languageFilter: document.getElementById("language-filter"),
  voiceSelect: document.getElementById("voice-select"),
  voiceMeta: document.getElementById("voice-meta"),
  speedSlider: document.getElementById("speed-slider"),
  speedValue: document.getElementById("speed-value"),
  blendToggle: document.getElementById("blend-toggle"),
  blendControls: document.getElementById("blend-controls"),
  secondaryVoiceSelect: document.getElementById("secondary-voice-select"),
  blendSlider: document.getElementById("blend-slider"),
  blendValue: document.getElementById("blend-value"),
  playerEmpty: document.getElementById("player-empty"),
  playerActive: document.getElementById("player-active"),
  metricsStrip: document.getElementById("metrics-strip"),
  metricDuration: document.getElementById("metric-duration"),
  metricRtf: document.getElementById("metric-rtf"),
  metricRate: document.getElementById("metric-rate"),
  audioElement: document.getElementById("audio-element"),
  downloadLink: document.getElementById("download-link"),
  waveformCanvas: document.getElementById("waveform-canvas"),
  takesCard: document.getElementById("takes-card"),
  takesCount: document.getElementById("takes-count"),
  takesList: document.getElementById("takes-list"),
};

function updateCharCount() {
  const len = elements.scriptInput.value.length;
  elements.charCount.textContent = `${len} / 5000`;
}

function showError(message) {
  elements.errorBanner.textContent = message;
  elements.errorBanner.hidden = false;
}

function clearError() {
  elements.errorBanner.hidden = true;
  elements.errorBanner.textContent = "";
}

function populateLanguageFilter(voices) {
  const langs = new Map();
  voices.forEach((v) => {
    if (!langs.has(v.language_code)) {
      langs.set(v.language_code, v.language_name);
    }
  });

  elements.languageFilter.innerHTML = '<option value="all">All Languages</option>';
  for (const [code, name] of langs.entries()) {
    const opt = document.createElement("option");
    opt.value = code;
    opt.textContent = `${name} (${code})`;
    elements.languageFilter.appendChild(opt);
  }
}

function populateVoiceSelects(langCode = "all") {
  const filtered =
    langCode === "all"
      ? state.voices
      : state.voices.filter((v) => v.language_code === langCode);

  const prevPrimary = elements.voiceSelect.value;
  elements.voiceSelect.innerHTML = "";

  filtered.forEach((v) => {
    const opt = document.createElement("option");
    opt.value = v.id;
    opt.textContent = `${v.name} — ${v.gender} (${v.language_name})`;
    elements.voiceSelect.appendChild(opt);
  });

  if (filtered.some((v) => v.id === prevPrimary)) {
    elements.voiceSelect.value = prevPrimary;
  } else if (filtered.some((v) => v.id === "af_heart")) {
    elements.voiceSelect.value = "af_heart";
  }

  // Secondary voice always lists all voices so cross-accent blending works
  if (elements.secondaryVoiceSelect.options.length === 0) {
    state.voices.forEach((v) => {
      const opt = document.createElement("option");
      opt.value = v.id;
      opt.textContent = `${v.name} — ${v.gender} (${v.language_name})`;
      elements.secondaryVoiceSelect.appendChild(opt);
    });
    if (state.voices.some((v) => v.id === "bm_george")) {
      elements.secondaryVoiceSelect.value = "bm_george";
    }
  }

  updateVoiceMeta();
}

function updateVoiceMeta() {
  const selected = state.voices.find((v) => v.id === elements.voiceSelect.value);
  if (selected) {
    elements.voiceMeta.textContent = `ID: ${selected.id} · ${selected.language_name}`;
  } else {
    elements.voiceMeta.textContent = "";
  }
}

async function drawWaveformFromBlob(blob) {
  const canvas = elements.waveformCanvas;
  const ctx = canvas.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(300, Math.floor(rect.width * dpr));
  canvas.height = Math.floor(72 * dpr);
  ctx.scale(dpr, dpr);

  const width = rect.width || 600;
  const height = 72;
  ctx.clearRect(0, 0, width, height);

  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const audioCtx = new AudioCtx();
    const arrayBuffer = await blob.arrayBuffer();
    const audioBuffer = await audioCtx.decodeAudioData(arrayBuffer);
    const data = audioBuffer.getChannelData(0);

    const bars = Math.floor(width / 4);
    const step = Math.max(1, Math.floor(data.length / bars));
    const mid = height / 2;

    ctx.fillStyle = "#B84A28";
    for (let i = 0; i < bars; i++) {
      let peak = 0;
      const start = i * step;
      for (let j = 0; j < step; j++) {
        const val = Math.abs(data[start + j] || 0);
        if (val > peak) peak = val;
      }
      const barHeight = Math.max(3, peak * (height - 14));
      ctx.fillRect(i * 4, mid - barHeight / 2, 2, barHeight);
    }
    await audioCtx.close();
  } catch {
    ctx.fillStyle = "#6E6A63";
    ctx.fillRect(0, height / 2 - 1, width, 2);
  }
}

function renderTakes() {
  if (state.takes.length === 0) {
    elements.takesCard.hidden = true;
    return;
  }
  elements.takesCard.hidden = false;
  elements.takesCount.textContent = `${state.takes.length} take${state.takes.length === 1 ? "" : "s"}`;
  elements.takesList.innerHTML = "";

  state.takes.forEach((take) => {
    const li = document.createElement("li");
    li.className = "take-item";

    const info = document.createElement("div");
    info.className = "take-info";

    const snippet = document.createElement("div");
    snippet.className = "take-snippet";
    snippet.textContent = take.text;

    const meta = document.createElement("div");
    meta.className = "take-meta mono";
    meta.textContent = `${take.voiceLabel} · ${take.speed}x · ${take.duration}s`;

    info.appendChild(snippet);
    info.appendChild(meta);

    const actions = document.createElement("div");
    actions.className = "take-actions";

    const playBtn = document.createElement("button");
    playBtn.type = "button";
    playBtn.className = "mini-btn";
    playBtn.textContent = "Load";
    playBtn.addEventListener("click", () => loadTakeIntoPlayer(take));

    const dlLink = document.createElement("a");
    dlLink.className = "mini-btn";
    dlLink.href = take.url;
    dlLink.download = `kokoro-${take.voiceId}.wav`;
    dlLink.textContent = "WAV";

    actions.appendChild(playBtn);
    actions.appendChild(dlLink);
    li.appendChild(info);
    li.appendChild(actions);
    elements.takesList.appendChild(li);
  });
}

function loadTakeIntoPlayer(take) {
  elements.playerEmpty.hidden = true;
  elements.playerActive.hidden = false;
  elements.metricsStrip.hidden = false;

  elements.metricDuration.textContent = `${take.duration}s`;
  elements.metricRtf.textContent = `RTF ${take.rtf}`;
  elements.metricRate.textContent = `${Math.round(Number(take.sampleRate) / 1000)} kHz`;

  elements.audioElement.src = take.url;
  elements.downloadLink.href = take.url;
  elements.downloadLink.download = `kokoro-${take.voiceId}.wav`;
  drawWaveformFromBlob(take.blob);
}

async function synthesize() {
  clearError();
  const text = elements.scriptInput.value.trim();
  if (!text) {
    showError("Please enter text to synthesize.");
    elements.scriptInput.focus();
    return;
  }

  const voice = elements.voiceSelect.value;
  const speed = Number(elements.speedSlider.value);
  const useBlend = elements.blendToggle.checked;
  const secondaryVoice = useBlend ? elements.secondaryVoiceSelect.value : null;
  const blendRatio = Number(elements.blendSlider.value) / 100;

  elements.synthesizeBtn.disabled = true;
  elements.synthesizeLabel.textContent = "Synthesizing...";

  try {
    const response = await fetch("/api/synthesize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        voice,
        secondary_voice: secondaryVoice,
        blend_ratio: blendRatio,
        speed,
      }),
    });

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || `Server returned ${response.status}`);
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const duration = response.headers.get("X-Audio-Duration") || "0.00";
    const rtf = response.headers.get("X-Real-Time-Factor") || "0.00";
    const sampleRate = response.headers.get("X-Sample-Rate") || "24000";

    const voiceObj = state.voices.find((v) => v.id === voice);
    const voiceLabel = useBlend && secondaryVoice && secondaryVoice !== voice
      ? `${voiceObj ? voiceObj.name : voice} + ${secondaryVoice}`
      : voiceObj ? voiceObj.name : voice;

    const take = {
      text,
      voiceId: voice,
      voiceLabel,
      speed: speed.toFixed(2),
      duration,
      rtf,
      sampleRate,
      blob,
      url,
    };

    state.takes.unshift(take);
    if (state.takes.length > 6) {
      const removed = state.takes.pop();
      URL.revokeObjectURL(removed.url);
    }

    loadTakeIntoPlayer(take);
    renderTakes();
    elements.audioElement.play().catch(() => {});
  } catch (err) {
    showError(err.message || "Synthesis failed.");
  } finally {
    elements.synthesizeBtn.disabled = false;
    elements.synthesizeLabel.textContent = "Synthesize Speech";
  }
}

async function init() {
  elements.scriptInput.value = PRESETS.editorial;
  updateCharCount();

  try {
    const [healthRes, voicesRes] = await Promise.all([
      fetch("/api/health"),
      fetch("/api/voices"),
    ]);

    if (!healthRes.ok || !voicesRes.ok) {
      throw new Error("Engine API unavailable");
    }

    const health = await healthRes.json();
    const voicesData = await voicesRes.json();
    state.voices = voicesData.voices || [];

    elements.statusDot.classList.add("ready");
    elements.statusText.textContent = `${health.model} · ${health.voice_count} voices ready`;

    populateLanguageFilter(state.voices);
    populateVoiceSelects("all");
  } catch (err) {
    elements.statusDot.classList.add("error");
    elements.statusText.textContent = "Engine offline";
    showError("Unable to reach the TTS backend. Verify the server is running.");
  }
}

// Event Listeners
elements.scriptInput.addEventListener("input", updateCharCount);
elements.clearBtn.addEventListener("click", () => {
  elements.scriptInput.value = "";
  updateCharCount();
  clearError();
  elements.scriptInput.focus();
});

document.querySelectorAll(".preset-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const key = btn.dataset.preset;
    if (PRESETS[key]) {
      elements.scriptInput.value = PRESETS[key];
      updateCharCount();
      clearError();
    }
  });
});

elements.languageFilter.addEventListener("change", (e) => {
  populateVoiceSelects(e.target.value);
});

elements.voiceSelect.addEventListener("change", updateVoiceMeta);

elements.speedSlider.addEventListener("input", (e) => {
  elements.speedValue.textContent = `${Number(e.target.value).toFixed(2)}x`;
});

elements.blendToggle.addEventListener("change", (e) => {
  elements.blendControls.hidden = !e.target.checked;
});

elements.blendSlider.addEventListener("input", (e) => {
  elements.blendValue.textContent = `${e.target.value}%`;
});

elements.synthesizeBtn.addEventListener("click", synthesize);

init();
