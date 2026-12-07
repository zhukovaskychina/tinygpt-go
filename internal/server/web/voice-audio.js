// Shared by AudioWorklet and deterministic protocol/DSP tests.
export class CaptureResampler {
  constructor(sourceRate, targetRate = 16000) {
    if (!(sourceRate > 0 && targetRate > 0)) throw new Error("无效采样率");
    this.ratio = sourceRate / targetRate;
    this.used = 0;
    this.sum = 0;
  }
  push(input) {
    const output = [];
    for (const sample of input) {
      let left = 1;
      while (left > 1e-9) {
        const weight = Math.min(left, this.ratio - this.used);
        this.sum += sample * weight;
        this.used += weight;
        left -= weight;
        if (this.ratio - this.used < 1e-9) {
          output.push(this.sum / this.ratio);
          this.sum = 0;
          this.used = 0;
        }
      }
    }
    return Float32Array.from(output);
  }
}

export class LinearResampler {
  constructor(sourceRate, targetRate) {
    this.step = sourceRate / targetRate;
    this.buffer = new Float32Array();
    this.position = 0;
  }
  push(input) {
    const data = new Float32Array(this.buffer.length + input.length);
    data.set(this.buffer); data.set(input, this.buffer.length);
    const output = [];
    while (this.position < data.length - 1) {
      const at = Math.floor(this.position);
      const fraction = this.position - at;
      output.push(data[at] * (1 - fraction) + data[at + 1] * fraction);
      this.position += this.step;
    }
    const consumed = Math.min(Math.floor(this.position), Math.max(0, data.length - 1));
    this.buffer = data.slice(consumed);
    this.position -= consumed;
    return Float32Array.from(output);
  }
}

export function decodeAudioFrame(buffer) {
  if (!(buffer instanceof ArrayBuffer) || buffer.byteLength < 18 || buffer.byteLength > 65536 || buffer.byteLength % 2) throw new Error("无效的语音数据帧");
  const view = new DataView(buffer);
  if (view.getUint32(0, false) !== 0x54475641) throw new Error("未知的语音数据格式");
  const turn = view.getUint32(4, true);
  const sequence = view.getUint32(8, true);
  const rate = view.getUint32(12, true);
  if (!turn || rate < 8000 || rate > 96000) throw new Error("语音采样率或轮次无效");
  return { turn, sequence, rate, pcm: buffer.slice(16) };
}

export class VoiceTurns {
  constructor() { this.latest = 0; this.clear(); }
  begin(turn) {
    if (!Number.isInteger(turn) || turn <= this.latest || turn > 0xffffffff) return false;
    this.latest = turn; this.turn = turn; this.sequence = 0; this.ended = false; this.acknowledged = false;
    return true;
  }
  clear() { this.turn = 0; this.sequence = 0; this.ended = false; this.acknowledged = false; }
  accept(frame) {
    if (frame.turn !== this.turn) return false;
    if (frame.sequence !== this.sequence) throw new Error("语音片段顺序错误");
    this.sequence++;
    return true;
  }
  end(turn) { if (turn === this.turn) this.ended = true; }
  drained(turn) {
    if (turn !== this.turn || !this.ended || this.acknowledged) return false;
    this.acknowledged = true;
    return true;
  }
}
