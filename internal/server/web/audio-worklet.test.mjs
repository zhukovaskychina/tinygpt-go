import test from "node:test";
import assert from "node:assert/strict";
const processors = new Map();
globalThis.sampleRate = 48000;
globalThis.AudioWorkletProcessor = class { constructor() { this.messages=[]; this.port={ postMessage:(m)=>this.messages.push(m) }; } };
globalThis.registerProcessor = (name, implementation) => processors.set(name, implementation);
await import("./audio-worklet.js");

test("capture MessagePort backlog is bounded when browser main thread stalls",()=>{
 const c=new (processors.get("tinygpt-capture"))();
 c.port.onmessage({data:{type:"pause",paused:false}});
 for(let i=0;i<1000;i++)c.process([[new Float32Array(128).fill(.1)]]);
 assert.equal(c.messages.filter(x=>x.type==="pcm").length,16);
 assert.equal(c.messages.filter(x=>x.type==="error").length,1);
});
test("muted capture produces no microphone packets",()=>{
 const c=new (processors.get("tinygpt-capture"))();
 for(let i=0;i<100;i++)c.process([[new Float32Array(128).fill(.3)]]);
 assert.equal(c.messages.length,0);
});
test("playback acknowledges after samples render and clears interrupted speech",()=>{
 const p=new (processors.get("tinygpt-playback"))();
 p.port.onmessage({data:{type:"clear",turn:1}});
 const pcm=new Int16Array(240).fill(10000).buffer;
 p.port.onmessage({data:{type:"audio",turn:1,rate:24000,pcm}});
 p.port.onmessage({data:{type:"end",turn:1}});
 assert.equal(p.messages.length,0);
 for(let i=0;i<4;i++)p.process([],[[new Float32Array(128)]]);
 assert.deepEqual(p.messages,[{type:"drained",turn:1}]);
 p.port.onmessage({data:{type:"clear",turn:2}});
 const output=new Float32Array(128);p.process([],[[output]]);
 assert.ok(output.every(x=>x===0));
});
test("playback meter follows rendered PCM, settles to zero, and stays bounded",()=>{
 const p=new (processors.get("tinygpt-playback"))();
 p.port.onmessage({data:{type:"clear",turn:7}});
 p.port.onmessage({data:{type:"audio",turn:7,rate:48000,pcm:new Int16Array(9600).fill(16384).buffer}});
 for(let i=0;i<150;i++)p.process([],[[new Float32Array(128)]]);
 const levels=p.messages.filter(x=>x.type==="level");
 assert.ok(levels.some(x=>x.turn===7&&x.level>.49&&x.level<.51));
 assert.equal(levels.at(-1).level,0);
 assert.ok(levels.length<=9,"meter messages must be bounded to 20 per second");
 const count=p.messages.length;
 for(let i=0;i<100;i++)p.process([],[[new Float32Array(128)]]);
 assert.equal(p.messages.length,count,"idle silence must not keep sending meter messages");
 p.port.onmessage({data:{type:"clear",turn:8}});
 for(let i=0;i<30;i++)p.process([],[[new Float32Array(128)]]);
 assert.equal(p.messages.length,count,"clear must discard the old meter window");
});
