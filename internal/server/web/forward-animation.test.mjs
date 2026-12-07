import assert from "node:assert/strict";
import test from "node:test";
import { makeForwardSteps, createTimeline } from "./forward-animation.js";

function fixture() {
  const vector = [1, 2, 3, 4];
  const block = Object.fromEntries(["input", "normalized", "q", "k", "v", "combined", "attention_projected", "after_attention", "ffn_norm", "ffn_pre_activation", "ffn_activated", "ffn_projected", "output"].map(key => [key, vector]));
  block.attention = [[.25, .75], [.5, .5]];
  return [{config:{dim:4,heads:2,layers:2,vocab_size:7},head_dim:2,activation:"ReLU"},
    {tokens:[{id:0},{id:3}],trace:{embedding:vector,blocks:[block,block],final_norm:vector},logits:[1,2,3,4,5,6,7],probabilities:[.1,.1,.1,.1,.1,.2,.3],next_token:{label:"你",id:3}}];
}

test("timeline visits every real layer and head and preserves tensor sources", () => {
  const [metadata, trace] = fixture();
  const steps = makeForwardSteps(metadata, trace);
  assert.equal(steps[0].key, "input");
  assert.equal(steps.at(-1).key, "next");
  assert.deepEqual(steps.filter(s => s.head != null).map(s => [s.stage,s.head]), [["block-0",0],["block-0",1],["block-1",0],["block-1",1]]);
  assert.equal(steps.find(s => s.key === "b1-up").values, trace.trace.blocks[1].ffn_pre_activation);
  assert.equal(steps.find(s => s.key === "softmax").values, trace.probabilities);
});

test("pause, single step, speed and cancellation leave no stale scheduled frame", () => {
  let pending = null;
  let delay;
  const frames = [];
  const player = createTimeline({ onFrame:frame => frames.push(frame.key), schedule:(fn,ms) => { pending=fn; delay=ms; return 1; }, cancel:() => { pending=null; } });
  player.load([{key:"one"},{key:"two"},{key:"three"}]);
  player.play();
  assert.deepEqual(frames,["one"]);
  assert.equal(typeof pending,"function");
  player.pause();
  assert.equal(pending,null);
  player.step();
  assert.deepEqual(frames,["one","two"]);
  assert.equal(pending,null);
  player.setSpeed(2);
  player.play();
  assert.equal(delay,450);
  const tick = pending;
  pending = null;
  tick();
  assert.deepEqual(frames,["one","two","three"]);
  assert.equal(typeof pending,"function"); // final frame remains visible before handoff
  const finish=pending;pending=null;finish();
  assert.equal(pending,null);
  player.replay();
  assert.equal(frames.at(-1),"one");
  player.destroy();
  assert.equal(pending,null);
});

test("seeking pauses and replacing a run invalidates its scheduled callbacks", () => {
  let pending;
  const frames = [];
  const player = createTimeline({onFrame:frame=>frames.push(frame.key),schedule:fn=>{pending=fn;return 1},cancel:()=>{pending=null}});
  player.load([{key:"old1"},{key:"old2"}]); player.play();
  const stale = pending;
  player.load([{key:"new1"},{key:"new2"}]); player.play();
  stale();
  assert.deepEqual(frames,["old1","new1"]);
  player.seek(1);
  assert.equal(frames.at(-1),"new2");
  assert.equal(pending,null);
});

test("natural completion can hand off to the next output token exactly once",()=>{
  let pending,completions=0,player;
  const frames=[];
  player=createTimeline({onFrame:frame=>frames.push(frame.key),onComplete:()=>{
    completions++;
    if(completions===1){player.load([{key:"next-token"}]);player.play()}
  },schedule:fn=>{pending=fn;return 1},cancel:()=>{pending=null}});
  player.load([{key:"first"},{key:"output"}]);player.play();
  const tick=pending;pending=null;tick();
  assert.deepEqual(frames,["first","output"]);
  assert.equal(completions,0);
  const finish=pending;pending=null;finish();
  assert.deepEqual(frames,["first","output","next-token"]);
  assert.equal(completions,1);
  const nextFinish=pending;pending=null;nextFinish();
  assert.equal(completions,2);
  player.pause();player.setSpeed(4);player.destroy();
  assert.equal(completions,2);
});

test("pause during final-frame dwell prevents automatic token handoff",()=>{
  let pending,completed=0;
  const player=createTimeline({onFrame:()=>{},onComplete:()=>completed++,schedule:fn=>{pending=fn;return 1},cancel:()=>{pending=null}});
  player.load([{key:"selected-output"}]);player.play();
  const stale=pending;player.pause();stale();
  assert.equal(completed,0);
  assert.equal(pending,null);
});
