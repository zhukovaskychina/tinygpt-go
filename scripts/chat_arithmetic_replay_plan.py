"""Freeze train-only row indices or draw seven general chat rows and one targeted chat row per update."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import re


DEFAULT_SHA="fe7ffdded550c4fce87f3212bb23d9182d4cab5e6ad92cc29c601e2d635b2358"
EQ=re.compile(r"(抱歉，)?(-?\d+)(加|减|乘)(-?\d+)等于(-?\d+)(个?)。")
HISTORY=[
    (re.compile(r"再加(-?\d+)呢？"),"加","last-result"),
    (re.compile(r"再减(-?\d+)呢？"),"减","last-result"),
    (re.compile(r"再乘(-?\d+)呢？"),"乘","last-result"),
    (re.compile(r"再买(-?\d+)个呢？"),"加","last-result"),
    (re.compile(r"如果又吃了(-?\d+)个呢？"),"减","last-result"),
    (re.compile(r"那如果吃了(-?\d+)个呢？"),"减","first-original"),
]
CORRECTION=re.compile(r"不对，是(-?\d+)(加|减|乘)(-?\d+)。")
KINDS=("history","correction")


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def write(p,obj):
    p.write_bytes((json.dumps(obj,ensure_ascii=False,separators=(",",":"))+"\n").encode())


def eligibility(messages):
    equations=[];labels=[]
    for t in range(1,len(messages),2):
        q=messages[t-1]["content"].removeprefix("【对话】")
        gold=EQ.fullmatch(messages[t]["content"])
        if not gold:continue
        pref,x,op,y,z,_=gold.groups()
        a,b,c=map(int,(x,y,z))
        correct=a+b if op=="加" else a-b if op=="减" else a*b
        if c!=correct:raise ValueError("native gold equation is arithmetically false")
        corr=CORRECTION.fullmatch(q)
        if corr:
            if not pref or corr.groups()!=(x,op,y):raise ValueError("correction does not restate both operands")
            labels.append({"assistant_turn":(t+1)//2,"kind":"correction","operator":op,"left_source":"current-correction"})
        for pattern,expected_op,src in HISTORY:
            qm=pattern.fullmatch(q)
            if not qm:continue
            if not equations or pref or qm[1]!=y or op!=expected_op:raise ValueError("bad single-operand follow-up")
            prev=equations[-1][1] if src=="last-result" else equations[0][0]
            if x!=prev:raise ValueError("historical operand disagrees with its source")
            labels.append({"assistant_turn":(t+1)//2,"kind":"history","operator":op,"left_source":src})
            break
        equations.append((x,z))
    return labels,len(equations)


def freeze(replay,expected,out):
    if sha(replay)!=expected:raise ValueError("replay SHA mismatch")
    all_ids=[];pools={k:[] for k in KINDS};turns={};stats=Counter();num_equations=0
    with replay.open("rb") as f:
        for i,row in enumerate(map(json.loads,f)):
            if row["capability"]!="chat":continue
            all_ids.append(i)
            annotations,n=eligibility(row["messages"]);num_equations+=n
            if annotations:
                turns[str(i)]=annotations
                for k in sorted({r["kind"] for r in annotations}):pools[k].append(i)
                stats.update(r["left_source"] for r in annotations)
    if not all_ids or any(not v for v in pools.values()):raise ValueError("chat pools are empty")
    out.mkdir(parents=True,exist_ok=False)
    path=out/"indices.json"
    write(path,{"schema":"chat-seven-plus-one-v1","indexing":"zero based full replay JSONL; assistant_turn is one based",
        "replay_sha256":expected,"all_chat":all_ids,"eligible":pools,"turns":turns})
    lock={"schema":"chat-seven-plus-one-v1","source_sha256":expected,"indices_sha256":sha(path),
          "sampler_sha256":sha(Path(__file__)),"chat_rows":len(all_ids),"eligible_rows":{k:len(v) for k,v in pools.items()},
          "annotated_turns_by_source":dict(stats),"all_native_equations_checked":num_equations,
          "schedule":["history","history","correction"],"selection_inputs":["training replay only"]}
    write(out/"lock.json",lock);print(json.dumps(lock,ensure_ascii=False))


class ChatReplayPlan:
    """Pass the same main RNG at the original eight-chat-draw position; target randomness is stateless."""
    def __init__(self,folder,replay,seed=42,trainer_chat_rows=None):
        lock=json.loads((folder/"lock.json").read_bytes());idx=folder/"indices.json"
        if sha(idx)!=lock["indices_sha256"] or sha(replay)!=lock["source_sha256"] or sha(Path(__file__))!=lock["sampler_sha256"]:
            raise ValueError("chat replay plan inputs changed")
        data=json.loads(idx.read_bytes())
        if data["replay_sha256"]!=lock["source_sha256"] or data["schema"]!="chat-seven-plus-one-v1":
            raise ValueError("chat row index registry is incompatible")
        self.all_rows=data["all_chat"];self.eligible=data["eligible"];self.seed=seed
        if trainer_chat_rows is not None and list(trainer_chat_rows)!=self.all_rows:
            raise ValueError("trainer chat row index/order differs from the frozen replay")

    @staticmethod
    def target_kind(step):
        if not isinstance(step,int) or step<1:raise ValueError("optimizer step must start at one")
        return ("history","history","correction")[(step-1)%3]

    def draw(self,step,rng):
        kind=self.target_kind(step)
        # Consume exactly the original uniform eight draws to preserve the other pools' random trajectory.
        draws=[rng.choice(self.all_rows) for _ in range(8)]
        targeted=random.Random(f"chat-seven-plus-one-v1/{self.seed}/{step}")
        draws[-1]=targeted.choice(self.eligible[kind])
        return draws


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replay",type=Path,required=True);ap.add_argument("--expected-sha",default=DEFAULT_SHA)
    ap.add_argument("--out",type=Path,required=True);a=ap.parse_args()
    freeze(a.replay,a.expected_sha.lower(),a.out)
