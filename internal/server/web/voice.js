import { decodeAudioFrame, VoiceTurns } from "./voice-audio.js";
import { validGenerationMetrics, formatGenerationMetrics, generationMetricsDescription } from "./generation-metrics.js";

// Capture lifetime and response/playback lifetime are deliberately independent.
export class VoiceClient {
  constructor(callbacks = {}, env = globalThis) {
    this.callbacks = callbacks; this.env = env; this.active = false; this.generation = 0;
    this.turns = new VoiceTurns(); this.muted = false;
  }
  notify(type, detail) { this.callbacks[type]?.(detail); }
  send(event) { if (this.socket?.readyState === 1) this.socket.send(JSON.stringify(event)); }
  clearAudio(turn = 0) { this.playback?.port.postMessage({ type: "clear", turn }); this.notify("onLevel", 0); }
  interrupt() {
    const turn = this.turns.turn;
    this.clearAudio(); this.turns.clear(); this.send({ type: "interrupt" });
    if (turn) this.notify("onInterrupted", { turn_id: turn });
    if (this.active) this.notify("onState", this.muted ? "麦克风已静音" : "正在聆听");
  }
  mute(muted) {
    this.muted = muted;
    for (const track of this.media?.getAudioTracks() || []) track.enabled = !muted;
    this.capture?.port.postMessage({ type: "pause", paused: muted });
    this.interrupt(); this.send({ type: "mute", muted });
    this.notify("onState", muted ? "麦克风已静音" : "正在聆听");
  }
  async start({ baseURL = "/v1", key = "", model, messages }) {
    this.stop();
    const generation = ++this.generation;
    this.active = true; this.muted = false; this.turns = new VoiceTurns();
    this.controller = new AbortController();
    try {
      const AudioContext = this.env.AudioContext || this.env.webkitAudioContext;
      if (!AudioContext || !this.env.navigator?.mediaDevices?.getUserMedia || !this.env.AudioWorkletNode) throw new Error("此浏览器无法启用语音，请使用支持麦克风的新版浏览器和 HTTPS/localhost。");
      this.audio = new AudioContext({ latencyHint: "interactive" });
      await this.audio.resume();
      if (generation !== this.generation) return;
      const statusHeaders = key ? { Authorization: "Bearer " + key } : {};
      const health = await this.env.fetch(baseURL + "/voice/status", { headers: statusHeaders, signal: this.controller.signal });
      const capability = await health.json();
      if (generation !== this.generation) return;
      if (!health.ok || !capability.enabled) throw new Error(capability.message || "尚未配置本地 CPU 语音运行时。");
      this.notify("onState", "等待麦克风权限");
      const media = await this.env.navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      if (generation !== this.generation) { media.getTracks().forEach((track) => track.stop()); return; }
      this.media = media;
      for (const track of media.getAudioTracks()) track.enabled = !this.muted;
      for (const track of media.getTracks()) track.onended = () => { if (this.active) this.fail(new Error("麦克风已断开")); };
      await this.audio.audioWorklet.addModule("/audio-worklet.js");
      if (generation !== this.generation) return;
      this.playback = new this.env.AudioWorkletNode(this.audio, "tinygpt-playback", { numberOfInputs: 0, numberOfOutputs: 1, outputChannelCount: [1] });
      this.playback.connect(this.audio.destination);
      this.playback.port.onmessage = ({ data }) => {
        if (data.type === "error") this.fail(new Error(data.message));
        if (data.type === "level" && data.turn === this.turns.turn) this.notify("onLevel", data.level);
        if (data.type === "drained" && this.turns.drained(data.turn)) this.send({ type: "played", turn_id: data.turn });
      };
      const headers = { "Content-Type": "application/json" };
      if (key) headers.Authorization = "Bearer " + key;
      this.notify("onState", "正在连接语音服务");
      const response = await this.env.fetch(baseURL + "/voice/sessions", { method: "POST", headers, body: JSON.stringify({ model, messages }), signal: this.controller.signal });
      const ticket = await response.json();
      if (!response.ok) throw new Error(ticket.error?.message || "语音服务未就绪");
      if (generation !== this.generation) return;
      const url = new URL(baseURL + "/voice/stream", this.env.location.href);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:"; url.searchParams.set("ticket", ticket.ticket);
      const socket = new this.env.WebSocket(url); socket.binaryType = "arraybuffer"; this.socket = socket;
      socket.onmessage = (event) => { if (generation === this.generation) { try { this.receive(event.data); } catch (error) { this.fail(error); } } };
      socket.onerror = () => { if (generation === this.generation) this.fail(new Error("语音连接失败，请检查本地服务。")); };
      socket.onclose = () => { if (generation === this.generation) this.fail(new Error("语音连接已关闭。")); };
      this.capture = new this.env.AudioWorkletNode(this.audio, "tinygpt-capture", { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] });
      this.capture.port.onmessage = ({ data }) => {
        if (data.type === "error") { this.fail(new Error(data.message)); return; }
        if (data.type === "pcm") this.capture?.port.postMessage({ type: "credit" });
        if (!this.active || this.muted || this.socket?.readyState !== 1 || data.type !== "pcm") return;
        if (this.socket.bufferedAmount > 128 * 1024) { this.fail(new Error("语音上传积压，请重新连接。")); return; }
        this.socket.send(data.pcm);
      };
      this.source = this.audio.createMediaStreamSource(media); this.source.connect(this.capture);
      // Keep capture processing alive without ever feeding microphone audio to speakers.
      this.silence = this.audio.createGain(); this.silence.gain.value = 0;
      this.capture.connect(this.silence); this.silence.connect(this.audio.destination);
    } catch (error) { if (generation === this.generation) this.fail(error); }
  }
  receive(data) {
    if (data instanceof ArrayBuffer) {
      const frame = decodeAudioFrame(data);
      if (this.turns.accept(frame)) this.playback.port.postMessage({ type: "audio", ...frame }, [frame.pcm]);
      return;
    }
    const e = JSON.parse(data);
    if (e.type === "ready") {
      this.capture?.port.postMessage({ type: "pause", paused: this.muted });
      if (this.muted) this.send({ type: "mute", muted: true });
      this.notify("onState", this.muted ? "麦克风已静音" : "正在聆听"); return;
    }
    if (e.type === "speech_start") {
      const previous = this.turns.turn;
      if (!this.turns.begin(e.turn_id)) return;
      if (previous) this.notify("onInterrupted", { turn_id: previous });
      this.clearAudio(e.turn_id); this.notify("onState", "正在听你说话"); return;
    }
    if (e.type === "error") {
      if (e.turn_id && e.turn_id !== this.turns.turn) return;
      this.clearAudio(); this.turns.clear(); this.notify("onError", e.message || "语音处理失败"); this.notify("onState", "正在聆听"); return;
    }
    if (e.type === "interrupted") {
      if (e.turn_id === this.turns.turn) { this.clearAudio(); this.turns.clear(); }
      this.notify("onInterrupted", e); return;
    }
    if (e.turn_id !== this.turns.turn) return;
    if (e.type === "transcript") this.notify("onTranscript", e);
    if (e.type === "generation_metrics") this.notify("onMetrics", e);
    if (e.type === "thinking") this.notify("onState", "正在思考");
    if (e.type === "answer_delta") { this.notify("onState", "正在回答"); this.notify("onDelta", e); }
    if (e.type === "answer_done") this.notify("onTextDone", e);
    if (e.type === "audio_done") { this.turns.end(e.turn_id); this.playback.port.postMessage({ type: "end", turn: e.turn_id }); }
    if (e.type === "turn_done") { this.notify("onLevel", 0); this.notify("onFinish", e); this.turns.clear(); this.notify("onState", "正在聆听"); }
  }
  fail(error) { this.stop(); this.notify("onError", error?.message || "语音模式出错"); }
  stop() {
    const wasActive = this.active; const turn = this.turns.turn;
    this.active = false; this.generation++; this.controller?.abort(); this.clearAudio(); this.turns.clear();
    if (this.socket) { this.socket.onclose = null; this.socket.onerror = null; this.socket.onmessage = null; this.socket.close(); this.socket = null; }
    for (const track of this.media?.getTracks() || []) { track.onended = null; track.stop(); }
    this.media = null;
    for (const node of [this.source, this.capture, this.silence, this.playback]) { if (node?.port) node.port.onmessage = null; node?.disconnect(); }
    this.source = this.capture = this.silence = this.playback = null;
    const audio = this.audio; this.audio = null;
    if (audio && audio.state !== "closed") void audio.close().catch(() => {});
    if (turn) this.notify("onInterrupted", { turn_id: turn });
    if (wasActive) this.notify("onClose");
  }
}

export function initVoice(callbacks) {
  const byId = (id) => document.getElementById(id);
  const panel = byId("voice-panel"), toggle = byId("toggle-voice"), status = byId("voice-status"), error = byId("voice-error");
  const captions = byId("voice-captions"), latest = byId("voice-latest"), hint = byId("voice-caption-hint");
  const bars = [...byId("voice-wave").children];
  const answers = new Map(); let following = true;
  const follow = () => { if (following) captions.scrollTop = captions.scrollHeight; latest.hidden = following; };
  captions.addEventListener("scroll", () => { following = captions.scrollHeight - captions.scrollTop - captions.clientHeight < 36; latest.hidden = following; });
  latest.addEventListener("click", () => { following = true; follow(); });
  const appendCaption = (role, text) => {
    const row = document.createElement("div"); row.className = "voice-caption " + role;
    const name = document.createElement("span"); name.className = "voice-caption-name"; name.textContent = role === "user" ? "你" : "TinyGPT";
    const content = document.createElement("p"); content.textContent = text;
    row.append(name, content); captions.append(row); hint.textContent = "上下滚动查看"; follow();
    return { row, content, name };
  };
  const finishCaption = (e, label) => {
    const answer = answers.get(e.turn_id); if (!answer) return;
    answer.name.textContent = label ? "TinyGPT · " + label : "TinyGPT";
    if (!answer.text) answer.content.textContent = label || "本次没有回答";
    answer.row.classList.remove("pending"); answers.delete(e.turn_id); follow();
  };
  const client = new VoiceClient({ ...callbacks,
    onState(text) { status.textContent = text; panel.dataset.state = text.includes("回答") ? "speaking" : text.includes("说话") ? "hearing" : "listening"; },
    onLevel(level) {
      const strength = Math.min(1, Math.sqrt(Math.max(0, level)) * 2.4);
      panel.dataset.audible = strength > .02 ? "true" : "false";
      bars.forEach((bar, i) => {
        const envelope = Math.sin((i + 1) / (bars.length + 1) * Math.PI);
        bar.style.height = (4 + strength * (10 + 28 * envelope) * (.7 + .3 * Math.cos(i * 1.8))) + "px";
      });
    },
    onTranscript(e) {
      appendCaption("user", e.text);
      const answer = appendCaption("assistant", "正在思考…"); answer.text = ""; answer.row.classList.add("pending"); answers.set(e.turn_id, answer);
      callbacks.onTranscript?.(e);
    },
    onDelta(e) { const answer = answers.get(e.turn_id); if (answer) { answer.text += e.text; answer.content.textContent = answer.text; answer.row.classList.remove("pending"); follow(); } callbacks.onDelta?.(e); },
    onFinish(e) { finishCaption(e, ""); callbacks.onFinish?.(e); },
    onMetrics(e) {
      if (!validGenerationMetrics(e.metrics)) return;
      const answer = answers.get(e.turn_id);
      if (answer) {
        if (!answer.metrics) { answer.metrics = document.createElement("span"); answer.metrics.className = "voice-caption-metrics"; answer.metrics.title = generationMetricsDescription; answer.row.append(answer.metrics); }
        answer.metrics.textContent = formatGenerationMetrics(e.metrics); follow();
      }
      callbacks.onMetrics?.(e);
    },
    onInterrupted(e) { finishCaption(e, "已停止"); callbacks.onInterrupted?.(e); },
    onError(text) {
      for (const turn_id of answers.keys()) finishCaption({ turn_id }, "回答出错");
      error.textContent = text; panel.hidden = false; if (!client.active) status.textContent = "语音已停止"; callbacks.onError?.(text);
    },
    onClose() { panel.hidden = true; toggle.setAttribute("aria-expanded", "false"); callbacks.onClose?.(); },
  });
  toggle.addEventListener("click", () => {
    if (client.active) { client.stop(); return; }
    callbacks.beforeStart?.(); error.textContent = ""; panel.hidden = false;
    toggle.setAttribute("aria-expanded", "true"); byId("voice-mute").textContent = "麦克风静音";
    const context = callbacks.getContext();
    captions.replaceChildren(); answers.clear(); following = true; hint.textContent = "说完后，识别文字会显示在这里";
    for (const message of context.messages || []) if (message.role === "user" || message.role === "assistant") appendCaption(message.role, message.content);
    follow(); void client.start(context); callbacks.onOpen?.();
  });
  byId("voice-exit").addEventListener("click", () => { client.stop(); panel.hidden = true; toggle.setAttribute("aria-expanded", "false"); });
  byId("voice-stop").addEventListener("click", () => client.interrupt());
  byId("voice-mute").addEventListener("click", () => { client.mute(!client.muted); byId("voice-mute").textContent = client.muted ? "恢复麦克风" : "麦克风静音"; });
  window.addEventListener("tinygpt:context-changed", () => client.stop());
  window.addEventListener("pagehide", () => client.stop());
  return client;
}
