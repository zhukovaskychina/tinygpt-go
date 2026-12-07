import assert from "node:assert/strict";
import test from "node:test";
import { tokenGroups, groupAttention } from "./neural-network.js";

test("token window covers each position once and always retains the last query",()=>{
  const tokens=Array.from({length:20},(_,i)=>({label:String(i),id:i}));
  for(const start of [0,4,12]) {
    const groups=tokenGroups(tokens,start);
    const positions=groups.flatMap(g=>g.positions).sort((a,b)=>a-b);
    assert.deepEqual(positions,Array.from({length:20},(_,i)=>i));
    assert.deepEqual(groups.at(-1).positions,[19]);
    assert.equal(groups.at(-1).current,true);
    assert.ok(groups.length<=9);
  }
});

test("collapsed attention uses total real probability mass without dropping tokens",()=>{
  const tokens=Array.from({length:20},(_,i)=>({label:String(i),id:i}));
  const weights=Array(20).fill(.05);
  const groups=tokenGroups(tokens,12);
  const values=groupAttention(weights,groups);
  assert.ok(Math.abs(values.reduce((a,b)=>a+b,0)-1)<1e-12);
  assert.ok(Math.abs(values[0]-.6)<1e-12);
  assert.equal(values.at(-1),.05);
});
