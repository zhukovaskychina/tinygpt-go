"""Score both original opened 2,000-scene panels with one local native checkpoint load."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime
import hashlib
import importlib.util
import json
import math
from pathlib import Path
from statistics import fmean
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[1]
GOAL=ROOT/"out/reasoning-expansion/clean-goal-20261201"
PRIOR=GOAL/"clean-twohop-name-stage-transfers-v1"
COURSE=ROOT/"data/reasoning-multihop-2hop-big/v2-clean"
DEFAULT=GOAL/"clean-twohop-S-to-triad-open-20261202-v1"
PERSONA=ROOT/"out/small-query-triad-release-20261202-v1/extracted/persona.json"
MODELS={"S1024":"8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b",
        "triad256":"dfe053fffb4db5330c3c6097bffdfaab95592da410e5f0481725ec631cc2413d",
        "triad1000":"5ce0c5bcdcb1e7f98cc9af9ba1d789d5e91132cd915b0fe810fb1b9a8a04b8ad",
        "triad-visit3000":"5bd6226c9f5bd6608a474f78b1621f58a88fbf40625013f431f1d5284d11c737",
        "triad-visit6000":"f8e312b9943a848573ada734f1e4d1deae9ab809864a26d9e5a62beaeadf102b"}


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def write(p,obj):
    with p.open("x",encoding="utf8",newline="\n") as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")


def check(ok,why):
    if not ok:
        raise ValueError(why)


def inputs():
    prior={s:read(PRIOR/f"G6k-{s}/inputs.json") for s in ("seen","held")}
    cases={"seen":COURSE/"eval-seen.jsonl","held":COURSE/"eval-holdout.jsonl"}
    for s,ref in prior.items():
        other=read(PRIOR/f"I2k-{s}/inputs.json")
        check(ref["sha256"]["cases"]==other["sha256"]["cases"]==sha(cases[s]) and
              (ref["greedy"],ref["strip_tag"],ref["batch_size"],ref["tokens"],ref["pack"])==(True,False,32,64,"paired"),
              "old true evaluation input differs from the public source")
        for n,p in (("persona",PERSONA),("torch_train",ROOT/"tools/torch_train.py"),("torch_gpt",ROOT/"tools/torch_gpt.py")):
            check(sha(p)==ref["sha256"][n]==other["sha256"][n],"old native reference differs: "+n)
    return prior,cases


def get_native(out,digest):
    folder=out/"historical"
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/"eval_binding_multihop.py"
    if not dest.exists():
        with tarfile.open(GOAL/"probe-evaluation-v1.tar.xz") as arc:
            code=arc.extractfile("scripts/eval_binding_multihop.py").read()
        check(hashlib.sha256(code).hexdigest()==digest,"archive scorer mismatch")
        with dest.open("xb") as f:
            f.write(code)
    check(sha(dest)==digest,"frozen scorer changed")
    spec=importlib.util.spec_from_file_location("original_clean_twohop_eval",dest)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod,dest


def review(out,rows,native,enc):
    raw=[json.loads(s) for s in (out/"raw.jsonl").read_bytes().splitlines()]
    check(len(raw)==len(rows)==4000 and len({r["id"] for r in raw})==4000,"partial or duplicate row")
    groups=defaultdict(list)
    for got,expected in zip(raw,rows,strict=True):
        check(all(got[k]==expected[k] for k in ("id","question","answer","view","group","slot","style","hops")),"native result does not align with case")
        target=enc.encode(expected["messages"][1]["content"])
        check(got["gold_ids"][:-2]==target and got["correct"]==(got["output_ids"]==target and got["finish_reason"] in ("eos","newline")) and
              math.isfinite(got["three_class_ce"]),"wrong strict correctness or CE")
        groups[got["group"]].append(got)
    check(len(groups)==2000 and all({r["view"] for r in members}=={"base","rename"} and len({r["answer"] for r in members})==1
          for members in groups.values()),"unpaired groups")
    def count(seq):
        return dict(correct=sum(r["correct"] for r in seq),n=len(seq))
    def surface(seq):
        return dict(**count(seq),answer_conditional_CE=fmean(r["three_class_ce"] for r in seq),
                    full_vocab_answer_char_CE=fmean(v for r in seq for v in r["answer_token_ce"]),
                    format_and_stop=sum(r["format_ok"] and r["finish_reason"] in ("eos","newline") for r in seq),
                    stops=dict(Counter(r["finish_reason"] for r in seq)))
    def pairs(seq):
        return dict(both=sum(all(r["correct"] for r in q) for q in seq),n=len(seq),
                    identical=sum(q[0]["output_ids"]==q[1]["output_ids"] and q[0]["finish_reason"]==q[1]["finish_reason"] for q in seq))
    summary=native.summarize(raw,"paired")
    summary["raw_sha256"]=sha(out/"raw.jsonl")
    if (out/"summary.json").exists():
        check(read(out/"summary.json")==summary,"old summary mismatches current raw")
    else:
        write(out/"summary.json",summary)
    both=pairs(list(groups.values()))
    group_scores=summary["groups"]
    check(summary["all_rows"]["strict_exact_and_stop"]["correct"]==count(raw)["correct"] and
          any(v["n"]==both["n"] and v["correct"]==both["both"] for v in group_scores.values()),"independent counts differ")
    audit=dict(raw_sha256=summary["raw_sha256"],case_rows=len(raw),scene_groups=len(groups),all=surface(raw),both=both,
          by_view={view:surface([r for r in raw if r["view"]==view]) for view in ("base","rename")},
          by_gold={gold:dict(rows=surface([r for r in raw if r["answer"]==gold]),
                    paired=pairs([rs for rs in groups.values() if rs[0]["answer"]==gold])) for gold in ("是","否","无法确定")})
    if not (out/"verified.json").exists():
        write(out/"verified.json",audit)
    else:
        check(read(out/"verified.json")==audit,"independent review differs")
    return audit


def run(a):
    import torch
    sys.path.insert(0,str(ROOT/"tools"))
    import torch_gpt as tg
    import torch_train as tt
    if not 1<=a.threads<=4:
        raise ValueError("this worker uses a single low-thread CPU process")
    torch.set_num_threads(a.threads)
    torch.set_num_interop_threads(1)
    ref,cases=inputs()
    native,script=get_native(a.out,ref["seen"]["sha256"]["script"])
    model_sha=sha(a.model)
    check(model_sha==MODELS[a.name],"wrong checkpoint")
    if a.name.startswith("triad"):
        side=read(Path(str(a.model)+".meta.json"))
        check(side["checkpoint_sha256"]==model_sha and side["init_sha256"]==MODELS["S1024"] and
              side["settings"]["graph_plan"]=="triad-only","wrong small-course lineage")
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to("cpu")
    model.load_flat(flat)
    del flat
    model.eval()
    enc=tg.Encoder(vocab)
    prefix=tt.PREFIX.format(**read(PERSONA))
    for s,path in cases.items():
        folder=a.out/(a.name+"-"+s)
        folder.mkdir(exist_ok=True)
        policy={**ref[s],"device":"cpu","torch_version":str(torch.__version__),"sha256":{**ref[s]["sha256"],"model":model_sha}}
        check(policy["sha256"]["script"]==sha(script),"scorer changed")
        if (folder/"inputs.json").exists():
            check(read(folder/"inputs.json")==policy,"different prior attempt")
        else:
            write(folder/"inputs.json",policy)
        rows=native.load_rows(path,"paired",set(),0)
        prompts=[[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：") for r in rows]
        check(len(rows)==4000 and max(map(len,prompts))+64<=cfg["context"],"unexpected input size")
        raw=folder/"raw.jsonl"
        prev=[json.loads(line) for line in raw.read_bytes().splitlines()] if raw.exists() else []
        check(len(prev)%32==0 and len(prev)<=4000 and all(a["id"]==b["id"] for a,b in zip(prev,rows)),"partial or misordered raw prefix")
        print("start",a.name,s,datetime.now().astimezone().isoformat(timespec="seconds"),"from",len(prev),flush=True)
        with raw.open("a",encoding="utf8",newline="\n") as f,torch.inference_mode():
            for i in range(len(prev),len(rows),32):
                sl=slice(i,i+32)
                result=native.measure_chunk(torch,tg,model,enc,prompts[sl],rows[sl],64,"cpu")
                f.writelines(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n" for r in result)
                f.flush()
                if i%640==0:
                    print(a.name,s,i+len(result),"/4000",datetime.now().astimezone().isoformat(timespec="seconds"),flush=True)
        audit=review(folder,rows,native,enc)
        print("finished",a.name,s,audit["both"],audit["all"]["correct"],audit["raw_sha256"],flush=True)
    print("finished_at="+datetime.now().astimezone().isoformat(timespec="seconds"),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--name",choices=MODELS,required=True)
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--out",type=Path,default=DEFAULT)
    p.add_argument("--threads",type=int,default=3)
    run(p.parse_args())
