"""Score the registered S depth prefix with the 3k visit-renamed checkpoint on low-priority CPU."""
import ctypes
from datetime import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from score_s_depth_open_prefix import BASE,COHORTS,RELEASE,ROOT,SEMANTICS,write
from compare_depth_orientation_scores import compare
from eval_binding_multihop import measure_chunk,sha
from eval_depth_course import Scores,addflag


PARENT=BASE/"s-depth-open-stitched-20261202-v1"
MODEL=BASE/"weights/mixed-2026-12-02-052746-per-visit-renamed-triad-3000.json"
WEIGHT="5bd6226c9f5bd6608a474f78b1621f58a88fbf40625013f431f1d5284d11c737"
SIDE="09a662c6e76e060fcb974134797492d563282c538adca09d8b255c5ebeed6191"
LOCK="44afc304d493db87893f2cebce65501c158cf276b3202d3b8c5b8c2afcce969a"
OUT=BASE/"visit3000-depth-open-3to9-20261202-v1"


def timestamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def commit(path,items):
    target=path.with_suffix(path.suffix+".partial-"+str(os.getpid()))
    with gzip.open(target,"xt",encoding="utf8",compresslevel=2) as f:
        for row in items:f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n")
    target.replace(path)


def read(path):
    with gzip.open(path,"rb") as f:return list(map(json.loads,f))


def verify_chunk(rows,old):
    assert len(rows)==len(old)==48
    for r,x in zip(rows,old,strict=True):
        assert all(r[k]==x[k] for k in ("id","answer","question","cell","world","arm","cohort","scene"))
        assert r["correct"]==(r["output_ids"]==r["gold_ids"][:-2] and r["finish_reason"] in ("eos","newline"))


def main():
    if os.name=="nt":
        win=ctypes.windll.kernel32
        proc=ctypes.c_void_p(-1)
        assert win.SetPriorityClass(proc,0x4000) and win.GetPriorityClass(proc)==0x4000
    else:
        os.nice(10)
    os.environ.update(CUDA_VISIBLE_DEVICES="",OMP_NUM_THREADS="4",MKL_NUM_THREADS="4",OPENBLAS_NUM_THREADS="4")
    sys.path.insert(0,str(ROOT/"tools"))
    import torch,torch_gpt as tg,torch_train as tt
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    assert not torch.cuda.is_available() and sha(MODEL)==WEIGHT and sha(Path(str(MODEL)+".meta.json"))==SIDE
    assert sha(PARENT/"selection.json")==LOCK
    spec=json.loads((PARENT/"selection.json").read_bytes())
    code=spec["code"].copy()
    assert code.pop("mixed-2026-12-02-025654-anchored-role-repair-1024.json")=="8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"
    for k,v in code.items():
        p=RELEASE/k if k=="persona.json" else ROOT/("tools" if k in ("torch_gpt.py","torch_train.py") else "scripts")/k
        assert sha(p)==v,(k,p)
    code[MODEL.name]=WEIGHT;code[Path(__file__).name]=sha(Path(__file__))
    refs=[]
    for label,rec in spec["panels"].items():
        d=PARENT/label
        assert sha(d/"raw.jsonl.gz")==json.loads((d/"summary.json").read_bytes())["raw_sha256"]
        fmt,home,manifest=SEMANTICS[rec["label"]]
        assert sha(Path(fmt.__file__))==rec["renderer"] and sha(home/"manifest.json")==manifest==rec["manifest"]
        assert sha(home/rec["source"]["file"])==rec["source"]["sha256"]
        refs.append(label)
    assert len(refs)==14
    OUT.mkdir(exist_ok=True)
    run=OUT/"inputs.json"
    stamp=dict(model_sha256=WEIGHT,sidecar=SIDE,selection_sha256=LOCK,code=code,batch_size=8,threads=4,
               gpu_visible=False,greedy=32,device="cpu",torch=str(torch.__version__),priority="below-normal",deployment=False)
    if run.exists():assert json.loads(run.read_bytes())==stamp
    else:write(run,stamp)
    print(f"started_at={timestamp()} selected=10752 batch=8 threads=4 cpu below_normal",flush=True)
    cfg,vocab,flat=tg.read_checkpoint(MODEL);net=tg.GPT(cfg).requires_grad_(False).eval();net.load_flat(flat);del flat
    enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**json.loads((RELEASE/"persona.json").read_bytes()))
    count=0;since=time.monotonic()
    with torch.inference_mode():
        for h in range(3,10):
            for name in ("tail","direction"):
                key=f"{name}-h{h}";rec=spec["panels"][key];fmt=SEMANTICS[name][0]
                folder=OUT/key;folder.mkdir(exist_ok=True);chunks=folder/"chunks";chunks.mkdir(exist_ok=True)
                result=[];scores=Scores();digest=hashlib.sha256()
                old=read(PARENT/key/"raw.jsonl.gz")
                lock={**code,"manifest.json":rec["manifest"],"depth_course_format.py":rec["renderer"],rec["source"]["file"]:rec["source"]["sha256"]}
                native_inputs={"source":rec["source"],"opened":True,"split":"open","depth":h,"cohorts":list(COHORTS),"limit":8,"device":"cpu",
                               "torch":str(torch.__version__),"batch_size":8,"greedy_tokens":32,"sha256":lock,"selection_sha256":LOCK}
                if (folder/"inputs.json").exists():assert json.loads((folder/"inputs.json").read_bytes())==native_inputs
                else:write(folder/"inputs.json",native_inputs)
                for plan in rec["plans"]:
                    flags={}
                    for co in COHORTS:
                        gold=list(fmt.rows(plan,co));q=chunks/(plan["id"]+"-"+co+".jsonl.gz")
                        before=old[len(result):len(result)+48]
                        if q.exists():
                            measured=read(q);verify_chunk(measured,before)
                        else:
                            measured=[]
                            for i in range(0,48,8):
                                rs=gold[i:i+8]
                                ids=[[tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：") for r in rs]
                                assert max(map(len,ids))+32<=cfg["context"]
                                for r in rs:r.update(slot="label",view=r["arm"],style=r["profile"])
                                ms=measure_chunk(torch,tg,net,enc,ids,rs,32,"cpu")
                                for r,m in zip(rs,ms,strict=True):m.update({k:r[k] for k in ("scene","arm","world","cell","cohort")})
                                measured.extend(ms)
                            verify_chunk(measured,before);commit(q,measured)
                        for r in measured:
                            digest.update(json.dumps([r["id"],r["question"],r["answer"]],ensure_ascii=False,separators=(",",":")).encode()+b"\n")
                        result.extend(measured);count+=48
                        flags[co]=scores.update(plan,co,measured)
                        print(f"at={timestamp()} panel={key} cohort={co} scene={plan['id']} rows={count}/10752 elapsed={time.monotonic()-since:.1f}s",flush=True)
                    for k in flags["familiar"]:addflag(scores.joint["familiar+public_novel/"+k],flags["familiar"][k] and flags["public_novel"][k])
                assert digest.hexdigest()==rec["rendered_rows_sha256"] and len(result)==768
                raw=folder/"raw.jsonl.gz"
                if raw.exists():assert read(raw)==result
                else:commit(raw,result)
                summary={**scores.summary(),"raw_sha256":sha(raw)}
                if (folder/"summary.json").exists():assert json.loads((folder/"summary.json").read_bytes())==summary
                else:write(folder/"summary.json",summary)
            comp=compare(OUT/f"tail-h{h}",OUT/f"direction-h{h}")
            name=OUT/f"h{h}-comparison.json"
            if name.exists():assert json.loads(name.read_bytes())==comp
            else:write(name,comp)
    assert count==10752
    if not (OUT/"finished.json").exists():write(OUT/"finished.json",dict(finished_at=timestamp(),rows=count,selection_sha256=LOCK))
    print(f"finished_at={timestamp()} rows={count}",flush=True)


if __name__=="__main__":main()
