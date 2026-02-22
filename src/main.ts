/**
 * Voxa — Main Application Entry Point
 *
 * Manages WebSocket connection to backend, microphone capture,
 * screen capture via Tauri IPC, and audio playback.
 */

import "./styles/main.css";

// ─── Types ───────────────────────────────────────────────────────
interface VoxaMessage {
  type: string;
  [key: string]: unknown;
}

type VoxaState = "idle" | "listening" | "thinking" | "speaking" | "error";

// ─── State ───────────────────────────────────────────────────────
let ws: WebSocket | null = null;
let mediaStream: MediaStream | null = null;
let audioContext: AudioContext | null = null;
let scriptProcessor: ScriptProcessorNode | null = null;
let isListening = false;
let currentState: VoxaState = "idle";
let playbackQueue: ArrayBuffer[] = [];
let isPlaying = false;
let isCapturing = false;
let captureTimer: number | null = null;

// ─── DOM Elements ────────────────────────────────────────────────
const orb = document.getElementById("orb")!;
const statusLabel = document.getElementById("status-label")!;
const transcriptPanel = document.getElementById("transcript-panel")!;
const transcriptMessages = document.getElementById("transcript-messages")!;
const interimText = document.getElementById("interim-text")!;
const textInput = document.getElementById("text-input") as HTMLInputElement;
const btnMic = document.getElementById("btn-mic")!;
const btnSend = document.getElementById("btn-send")!;
const btnScreenshot = document.getElementById("btn-screenshot")!;
const btnSettings = document.getElementById("btn-settings")!;
const btnCloseSettings = document.getElementById("btn-close-settings")!;
const btnClear = document.getElementById("btn-clear")!;
const settingsPanel = document.getElementById("settings-panel")!;
const settingBackendUrl = document.getElementById("setting-backend-url") as HTMLInputElement;
const micIconOn = document.getElementById("mic-icon-on")!;
const micIconOff = document.getElementById("mic-icon-off")!;
const waveformCanvas = document.getElementById("waveform-canvas") as HTMLCanvasElement;

// ─── Waveform Visualization ──────────────────────────────────────
let waveformCtx: CanvasRenderingContext2D | null = null;
let analyserNode: AnalyserNode | null = null;
let waveformAnimId: number | null = null;

function initWaveform() {
  waveformCtx = waveformCanvas.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  const size = 120;
  waveformCanvas.width = size * dpr;
  waveformCanvas.height = size * dpr;
  waveformCtx?.scale(dpr, dpr);
}

function drawWaveform() {
  if (!waveformCtx || !analyserNode) return;

  const bufferLength = analyserNode.frequencyBinCount;
  const dataArray = new Uint8Array(bufferLength);
  analyserNode.getByteTimeDomainData(dataArray);

  const size = 120;
  const cx = size / 2;
  const cy = size / 2;
  const radius = 42;

  waveformCtx.clearRect(0, 0, size, size);
  waveformCtx.beginPath();
  waveformCtx.strokeStyle = "rgba(6, 182, 212, 0.5)";
  waveformCtx.lineWidth = 2;

  for (let i = 0; i < bufferLength; i++) {
    const angle = (i / bufferLength) * Math.PI * 2 - Math.PI / 2;
    const amplitude = (dataArray[i] - 128) / 128;
    const r = radius + amplitude * 14;
    const x = cx + Math.cos(angle) * r;
    const y = cy + Math.sin(angle) * r;

    if (i === 0) waveformCtx.moveTo(x, y);
    else waveformCtx.lineTo(x, y);
  }

  waveformCtx.closePath();
  waveformCtx.stroke();

  if (isListening) {
    waveformAnimId = requestAnimationFrame(drawWaveform);
  }
}

// ─── State Management ────────────────────────────────────────────
function setState(state: VoxaState) {
  currentState = state;

  // Update orb class
  orb.className = `orb orb--${state}`;

  // Update status label
  const labels: Record<VoxaState, string> = {
    idle: "Ready",
    listening: "Listening...",
    thinking: "Thinking...",
    speaking: "Speaking...",
    error: "Error",
  };
  statusLabel.textContent = labels[state];

  // Show/hide transcript panel
  if (state !== "idle") {
    transcriptPanel.classList.remove("transcript-panel--hidden");
  }

  // Clear assistant message reference on new turns
  if (state === "thinking" || state === "listening") {
    currentAssistantMsgEl = null;
  }
}

// ─── WebSocket ───────────────────────────────────────────────────
function connectWebSocket() {
  const url = settingBackendUrl.value || "ws://127.0.0.1:8765/ws";
  ws = new WebSocket(url);

  ws.onopen = () => {
    console.log("[Voxa] Connected to backend");
    setState("idle");
  };

  ws.onmessage = (event) => {
    const data: VoxaMessage = JSON.parse(event.data);
    handleServerMessage(data);
  };

  ws.onerror = (err) => {
    console.error("[Voxa] WebSocket error:", err);
    setState("error");
    statusLabel.textContent = "Connection failed";
  };

  ws.onclose = () => {
    console.log("[Voxa] Disconnected");
    setState("idle");
    statusLabel.textContent = "Disconnected";
    // Auto-reconnect after 3s
    setTimeout(connectWebSocket, 3000);
  };
}

function send(data: VoxaMessage) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(data));
  }
}

function handleServerMessage(data: VoxaMessage) {
  switch (data.type) {
    case "connected":
      console.log(`[Voxa] Server v${data.version}`);
      break;

    case "transcript":
      handleTranscript(data);
      break;

    case "state":
      setState(data.state as VoxaState);
      break;

    case "response_text":
      handleResponseText(data);
      break;

    case "response_audio":
      handleResponseAudio(data);
      break;

    case "response_done":
      setState("idle");
      break;

    case "interrupted":
      stopPlayback();
      break;

    case "error":
      console.error("[Voxa] Server error:", data.message);
      setState("error");
      statusLabel.textContent = `Error: ${data.message}`;
      setTimeout(() => setState("idle"), 3000);
      break;
  }
}

// ─── Transcript Handling ─────────────────────────────────────────
let currentAssistantMsgEl: HTMLElement | null = null;

function handleTranscript(data: VoxaMessage) {
  const text = data.accumulated as string || data.text as string;
  if (data.speech_final && text) {
    addMessage("user", text);
    interimText.textContent = "";
  } else {
    interimText.textContent = text || "";
  }
}

function handleResponseText(data: VoxaMessage) {
  const accumulated = data.accumulated as string;
  if (!currentAssistantMsgEl) {
    currentAssistantMsgEl = addMessage("assistant", accumulated);
  } else {
    const contentEl = currentAssistantMsgEl.querySelector(".message__content");
    if (contentEl) contentEl.textContent = accumulated;
  }
}

function addMessage(role: "user" | "assistant", content: string): HTMLElement {
  if (role === "user") {
    currentAssistantMsgEl = null;
  }

  const msgEl = document.createElement("div");
  msgEl.className = `message message--${role}`;

  const roleEl = document.createElement("div");
  roleEl.className = "message__role";
  roleEl.textContent = role === "user" ? "You" : "Voxa";

  const contentEl = document.createElement("div");
  contentEl.className = "message__content";
  contentEl.textContent = content;

  msgEl.appendChild(roleEl);
  msgEl.appendChild(contentEl);
  transcriptMessages.appendChild(msgEl);

  // Auto-scroll
  transcriptMessages.scrollTop = transcriptMessages.scrollHeight;

  if (role === "assistant") {
    currentAssistantMsgEl = msgEl;
  }

  return msgEl;
}

// ─── Audio Playback ──────────────────────────────────────────────
function handleResponseAudio(data: VoxaMessage) {
  const audioB64 = data.audio as string;
  if (!audioB64) return;

  // Decode base64 to ArrayBuffer
  const binaryStr = atob(audioB64);
  const bytes = new Uint8Array(binaryStr.length);
  for (let i = 0; i < binaryStr.length; i++) {
    bytes[i] = binaryStr.charCodeAt(i);
  }

  playbackQueue.push(bytes.buffer);
  if (!isPlaying) playNextChunk();
}

async function playNextChunk() {
  if (playbackQueue.length === 0) {
    isPlaying = false;
    return;
  }

  isPlaying = true;
  const buffer = playbackQueue.shift()!;

  try {
    if (!audioContext) {
      audioContext = new AudioContext({ sampleRate: 24000 });
    } else if (audioContext.sampleRate !== 24000) {
      // Re-init if sample rate changed
      await audioContext.close();
      audioContext = new AudioContext({ sampleRate: 24000 });
    }

    // Convert LINEAR16 PCM to AudioBuffer
    const int16Array = new Int16Array(buffer);
    const floatArray = new Float32Array(int16Array.length);
    for (let i = 0; i < int16Array.length; i++) {
      floatArray[i] = int16Array[i] / 32768;
    }

    const audioBuffer = audioContext.createBuffer(1, floatArray.length, 24000);
    audioBuffer.copyToChannel(floatArray, 0);

    const source = audioContext.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(audioContext.destination);
    source.onended = () => playNextChunk();
    source.start();
  } catch (err) {
    console.error("[Voxa] Playback error:", err);
    playNextChunk();
  }
}

function stopPlayback() {
  playbackQueue = [];
  isPlaying = false;
}

// ─── Microphone Capture ──────────────────────────────────────────
async function startMicrophone() {
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        sampleRate: 24000,
        echoCancellation: true,
        noiseSuppression: true,
      },
    });

    audioContext = new AudioContext({ sampleRate: 24000 });
    const source = audioContext.createMediaStreamSource(mediaStream);

    // Analyser for waveform
    analyserNode = audioContext.createAnalyser();
    analyserNode.fftSize = 256;
    source.connect(analyserNode);

    // Processor to send audio chunks
    scriptProcessor = audioContext.createScriptProcessor(4096, 1, 1);
    source.connect(scriptProcessor);
    scriptProcessor.connect(audioContext.destination);

    scriptProcessor.onaudioprocess = (e) => {
      if (!isListening) return;

      const inputData = e.inputBuffer.getChannelData(0);
      // Convert float32 to int16
      const int16 = new Int16Array(inputData.length);
      for (let i = 0; i < inputData.length; i++) {
        const s = Math.max(-1, Math.min(1, inputData[i]));
        int16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }

      // Convert to base64
      const bytes = new Uint8Array(int16.buffer);
      let binary = "";
      for (let i = 0; i < bytes.byteLength; i++) {
        binary += String.fromCharCode(bytes[i]);
      }
      const audioB64 = btoa(binary);

      send({ type: "audio_chunk", audio: audioB64 });
    };

    isListening = true;
    setState("listening");
    btnMic.classList.add("active");
    micIconOn.classList.remove("hidden");
    micIconOff.classList.add("hidden");

    // Start waveform
    initWaveform();
    drawWaveform();

    console.log("[Voxa] Microphone started");
  } catch (err) {
    console.error("[Voxa] Mic error:", err);
    setState("error");
    statusLabel.textContent = "Microphone access denied";
  }
}

function stopMicrophone() {
  isListening = false;

  if (waveformAnimId) {
    cancelAnimationFrame(waveformAnimId);
    waveformAnimId = null;
  }

  if (scriptProcessor) {
    scriptProcessor.disconnect();
    scriptProcessor = null;
  }

  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop());
    mediaStream = null;
  }

  setState("idle");
  btnMic.classList.remove("active");
  micIconOn.classList.add("hidden");
  micIconOff.classList.remove("hidden");

  console.log("[Voxa] Microphone stopped");
}

function toggleMicrophone() {
  if (isListening) {
    stopMicrophone();
  } else {
    // Interrupt any ongoing response first
    if (currentState === "speaking" || currentState === "thinking") {
      send({ type: "interrupt" });
      stopPlayback();
    }
    startMicrophone();
  }
}

// ─── Screen Capture ──────────────────────────────────────────────
async function captureScreen() {
  if (isCapturing) return;

  try {
    isCapturing = true;
    // Try Tauri IPC first
    if (window.__TAURI__) {
      const { invoke } = await import("@tauri-apps/api/core");
      const screenshot: string = await invoke("capture_active_window");
      send({ type: "screenshot", image: screenshot });
      console.log("[Voxa] Screenshot captured via Tauri");
      return;
    }

    // Fallback: use getDisplayMedia for web
    const stream = await navigator.mediaDevices.getDisplayMedia({
      video: { width: 1920, height: 1080 },
    });

    const video = document.createElement("video");
    video.srcObject = stream;
    await video.play();

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d")!;
    ctx.drawImage(video, 0, 0);

    // Stop the stream
    stream.getTracks().forEach((t) => t.stop());

    // Convert to base64
    const dataUrl = canvas.toDataURL("image/png");
    const b64 = dataUrl.split(",")[1];
    send({ type: "screenshot", image: b64 });
    console.log("[Voxa] Screenshot captured via getDisplayMedia");
  } catch (err) {
    console.error("[Voxa] Screenshot error:", err);
  } finally {
    isCapturing = false;
  }
}

function startAutoCapture() {
  if (captureTimer) return;
  captureTimer = window.setInterval(captureScreen, 3000);
}

function stopAutoCapture() {
  if (captureTimer) {
    clearInterval(captureTimer);
    captureTimer = null;
  }
}

// ─── Event Listeners ─────────────────────────────────────────────
btnMic.addEventListener("click", toggleMicrophone);

btnScreenshot.addEventListener("click", captureScreen);

btnSend.addEventListener("click", async () => {
  const text = textInput.value.trim();
  if (text) {
    addMessage("user", text);
    // Force a fresh capture before sending the query
    await captureScreen();
    send({ type: "text_query", text });
    textInput.value = "";
    transcriptPanel.classList.remove("transcript-panel--hidden");
  }
});

textInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    btnSend.click();
  }
});

btnSettings.addEventListener("click", () => {
  settingsPanel.classList.toggle("settings-panel--hidden");
});

btnCloseSettings.addEventListener("click", () => {
  settingsPanel.classList.add("settings-panel--hidden");
});

btnClear.addEventListener("click", () => {
  transcriptMessages.innerHTML = "";
  currentAssistantMsgEl = null;
  send({ type: "new_session" });
});

orb.addEventListener("click", toggleMicrophone);

// Keyboard shortcut: Ctrl+Shift+V
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.shiftKey && e.key === "V") {
    e.preventDefault();
    toggleMicrophone();
  }
});

// ─── Initialize ──────────────────────────────────────────────────
declare global {
  interface Window {
    __TAURI__?: unknown;
  }
}

// Connect on load
connectWebSocket();
startAutoCapture();
