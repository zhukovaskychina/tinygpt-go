import test from "node:test";
import assert from "node:assert/strict";
import { VoiceClient } from "./voice.js";

function deferred() { let resolve; const promise = new Promise((r) => { resolve = r; }); return { promise, resolve }; }
function environment({ resume = Promise.resolve(), media, enabled = true } = {}) {
  const calls = { media: 0, closed: 0 };
  const track = { enabled: true, stop() { calls.stopped = true; } };
  const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  class Audio {
    state = "running";
    resume() { return resume; }
    close() { this.state = "closed"; calls.closed++; return Promise.resolve(); }
    audioWorklet = { addModule: () => new Promise(() => {}) };
  }
  return { calls, track, stream, env: {
    AudioContext: Audio, AudioWorkletNode: class {},
    navigator: { mediaDevices: { getUserMedia() { calls.media++; return media || Promise.resolve(stream); } } },
    fetch: async () => ({ ok: true, json: async () => ({ enabled }) }),
  } };
}
const config = { model: "test-rabbit", messages: [] };
test("exit during AudioContext resume cannot later request microphone", async () => {
  const resume = deferred(); const { env, calls } = environment({ resume: resume.promise });
  const c = new VoiceClient({}, env); const start = c.start(config); c.stop(); resume.resolve(); await start;
  assert.equal(calls.media, 0);
});
test("disabled backend never requests microphone permission", async () => {
  const { env, calls } = environment({ enabled: false });
  const c = new VoiceClient({}, env); await c.start(config);
  assert.equal(calls.media, 0); assert.equal(c.active, false); assert.equal(calls.closed, 1);
});
test("mute selected during microphone permission is applied to arriving track", async () => {
  const media = deferred(); const state = environment({ media: media.promise });
  const c = new VoiceClient({}, state.env); const start = c.start(config);
  await new Promise((r) => setImmediate(r)); c.mute(true); media.resolve(state.stream);
  await new Promise((r) => setImmediate(r));
  assert.equal(state.track.enabled, false); c.stop();
});
test("permission arriving after exit is immediately stopped", async () => {
  const media = deferred(); const state = environment({ media: media.promise });
  const c = new VoiceClient({}, state.env); const start = c.start(config);
  await new Promise((r) => setImmediate(r)); c.stop(); media.resolve(state.stream); await start;
  assert.equal(state.calls.stopped, true); assert.equal(c.active, false);
});
