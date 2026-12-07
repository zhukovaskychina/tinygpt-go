import test from "node:test";
import assert from "node:assert/strict";
import { CaptureResampler, LinearResampler, decodeAudioFrame, VoiceTurns } from "./voice-audio.js";

test("capture genuinely downsamples 48k and 44.1k across arbitrary blocks",()=>{
 for(const rate of [48000,44100]){
  const r=new CaptureResampler(rate,16000);let n=0;
  for(let i=0;i<rate;i+=127){const out=r.push(new Float32Array(Math.min(127,rate-i)).fill(.25));n+=out.length;for(const x of out)assert.ok(Math.abs(x-.25)<1e-6)}
  assert.ok(Math.abs(n-16000)<=1,`${rate}: got ${n}`);
 }
});
test("playback resampling preserves continuity across packet boundaries",()=>{
 const r=new LinearResampler(24000,48000);const a=r.push(Float32Array.of(0,.2,.4));const b=r.push(Float32Array.of(.6,.8,1));
 const all=[...a,...b];assert.equal(all.length,10);for(let i=0;i<all.length;i++)assert.ok(Math.abs(all[i]-i*.1)<1e-6)
});
function frame(turn,seq,rate=24000){const b=new ArrayBuffer(20);const v=new DataView(b);[84,71,86,65].forEach((x,i)=>v.setUint8(i,x));v.setUint32(4,turn,true);v.setUint32(8,seq,true);v.setUint32(12,rate,true);v.setInt16(16,32767,true);v.setInt16(18,-32768,true);return b}
test("PCM framing rejects malformed rate and preserves actual samples",()=>{
 const a=decodeAudioFrame(frame(3,0));assert.equal(a.turn,3);assert.equal(a.rate,24000);assert.deepEqual([...new Int16Array(a.pcm)],[32767,-32768]);
 assert.throws(()=>decodeAudioFrame(frame(3,0,1)));assert.throws(()=>decodeAudioFrame(new ArrayBuffer(17)))
});
test("old-turn audio and duplicate sequences cannot play after interrupt",()=>{
 const t=new VoiceTurns();t.begin(1);assert.ok(t.accept(decodeAudioFrame(frame(1,0))));assert.throws(()=>t.accept(decodeAudioFrame(frame(1,0))));
 t.begin(2);assert.equal(t.accept(decodeAudioFrame(frame(1,1))),false);assert.ok(t.accept(decodeAudioFrame(frame(2,0))));t.clear();assert.equal(t.accept(decodeAudioFrame(frame(2,1))),false)
});
test("played acknowledgement requires both audio end and actual drain",()=>{
 const t=new VoiceTurns();t.begin(4);assert.equal(t.drained(4),false);t.end(4);assert.equal(t.drained(3),false);assert.equal(t.drained(4),true);assert.equal(t.drained(4),false)
});
