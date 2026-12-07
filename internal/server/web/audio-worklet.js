import { CaptureResampler, LinearResampler } from "./voice-audio.js";

class TinyCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.resampler = new CaptureResampler(sampleRate, 16000);
    this.frame = new Int16Array(320);
    this.count = 0;
    this.paused = true;
    this.credits = 16;
    this.port.onmessage = ({ data }) => {
      if (data.type === "credit") this.credits = Math.min(16, this.credits + 1);
      if (data.type === "pause") { this.paused = data.paused; this.count = 0; }
    };
  }
  process(inputs) {
    if (this.paused) return true;
    const channels = inputs[0];
    if (!channels?.length) return true;
    const mono = new Float32Array(channels[0].length);
    for (const channel of channels) for (let i = 0; i < mono.length; i++) mono[i] += channel[i] / channels.length;
    const down = this.resampler.push(mono);
    for (const sample of down) {
      this.frame[this.count++] = Math.round(Math.max(-1, Math.min(1, sample)) * 32767);
      if (this.count === this.frame.length) {
        if (!this.credits) {
          this.paused = true; this.count = 0;
          this.port.postMessage({ type: "error", message: "浏览器音频处理积压，请重新开启语音。" });
          return true;
        }
        this.credits--;
        const buffer = this.frame.buffer;
        this.port.postMessage({ type: "pcm", pcm: buffer }, [buffer]);
        this.frame = new Int16Array(320); this.count = 0;
      }
    }
    return true;
  }
}

class TinyPlayback extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ring = new Float32Array(Math.ceil(sampleRate * 12));
    this.reset(0);
    this.port.onmessage = ({ data }) => {
      if (data.type === "clear") this.reset(data.turn || 0);
      if (data.turn !== this.turn || !this.turn) return;
      if (data.type === "end") this.ended = true;
      if (data.type !== "audio") return;
      if (this.rate && this.rate !== data.rate) { this.port.postMessage({ type: "error", message: "语音采样率发生变化" }); return; }
      if (!this.resampler) { this.rate = data.rate; this.resampler = new LinearResampler(data.rate, sampleRate); }
      const view = new DataView(data.pcm);
      const values = new Float32Array(view.byteLength / 2);
      for (let i = 0; i < values.length; i++) values[i] = view.getInt16(i * 2, true) / 32768;
      const output = this.resampler.push(values);
      if (this.available + output.length > this.ring.length) { this.port.postMessage({ type: "error", message: "语音播放缓冲超限" }); return; }
      for (const value of output) { this.ring[this.write] = value; this.write = (this.write + 1) % this.ring.length; }
      this.available += output.length;
    };
  }
  reset(turn) {
    this.turn = turn; this.read = 0; this.write = 0; this.available = 0; this.rate = 0; this.resampler = null; this.ended = false; this.reported = false;
    this.meterSamples = 0; this.meterEnergy = 0; this.meterActive = false;
  }
  process(_inputs, outputs) {
    const out = outputs[0];
    for (let i = 0; i < out[0].length; i++) {
      let value = 0;
      if (this.available) { value = this.ring[this.read]; this.read = (this.read + 1) % this.ring.length; this.available--; }
      for (const channel of out) channel[i] = value;
      this.meterEnergy += value * value; this.meterSamples++;
      // Measure rendered audio, rather than arriving packets or generated text.
      // One message per 50 ms while audible; one final zero, then silence.
      if (this.meterSamples >= sampleRate / 20) {
        const level = Math.sqrt(this.meterEnergy / this.meterSamples);
        if (level > .0001 || this.meterActive) this.port.postMessage({ type: "level", turn: this.turn, level });
        this.meterActive = level > .0001; this.meterSamples = 0; this.meterEnergy = 0;
      }
    }
    if (this.turn && this.ended && !this.available && !this.reported) {
      this.reported = true;
      this.port.postMessage({ type: "drained", turn: this.turn });
    }
    return true;
  }
}

registerProcessor("tinygpt-capture", TinyCapture);
registerProcessor("tinygpt-playback", TinyPlayback);
