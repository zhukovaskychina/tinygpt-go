"""Verify real first and second Adam updates and lossless restart on the frozen 48-family run."""
from collections import defaultdict
import gc
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import audit_anchored_plus_graph_sampler as old
from diverse_dag_training_input import TrainingInput, check, sha

ROOT=old.ROOT
OUT=old.OUT
D=ROOT/"data/reasoning-diagnostics"
RELEASE=OUT/"diverse-dag-stage-engine-20261202-v1"
PREM=OUT/"per-visit-premise-first-ce-engine-20261202-v1/engine"
SMALL=OUT/"anchored-S-plus-small-graph-144-engine-20261202-v1/engine"
H=OUT/"twohop-whole-scene-h-20261202-v2/engine"
TOOLS=ROOT/"tools"

def run():
    os.environ["CUDA_VISIBLE_DEVICES"]=""
    sys.path[:0]=list(map(str,(PREM,SMALL,H,old.G,TOOLS)))
    import torch
    from train_diverse_dag_stage import Trainer,Trace,save_snapshot,load_snapshot,tensor_sha,now,write
    import visit_premise_loss
    started=now()
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    check(not torch.cuda.is_available(),"CPU proof attempted CUDA")
    src=TrainingInput(D/"diverse-dag-twohop-visits-v1",OUT/"diverse-dag-visits-training-input-20261202-v1")
    weights=OUT/"reasoning-expansion/clean-goal-20261201/weights"
    models={"student":weights/"mixed-2026-12-02-025654-anchored-role-repair-1024.json",
            "parent":weights/"mixed-2026-12-02-021752-expanded-name-role-2k.json",
            "chat":weights/"mixed-2026-12-02-002857-binding-replay-foundation-10k.json",
            "tools":OUT/"elementary-20m/run1-full.json"}
    paths={**old.inputs(),"triad":src.root/"train.jsonl"}
    paths={n:p for n,p in paths.items() if n!="graph"}
    a=SimpleNamespace(device="cpu",cpu_threads=2,persona=OUT/"small-query-triad-scorer-20261202-v1/persona.json")
    needed=defaultdict(set)
    for n in (1,2):
        for name,i,_ in src.draw(n)[0]:
            needed[name].add(i)
    RELEASE.mkdir(exist_ok=True)
    ref=json.loads((PREM.parent/"real-S1024-weight-0.json").read_bytes())
    def adam_sha(model):
        digest=hashlib.sha256()
        for group in model.opt.param_groups:
            for p in group["params"]:
                for n,v in sorted(model.opt.state[p].items()):
                    digest.update(n.encode())
                    digest.update(v.detach().cpu().contiguous().numpy().tobytes())
        return digest.hexdigest()
    with TemporaryDirectory(prefix="dag-engine-",dir=RELEASE) as td:
        tmp=Path(td)
        files={}
        remap={}
        for name,ids in needed.items():
            files[name]=tmp/(name+".jsonl")
            remap[name]={}
            with paths[name].open("rb") as original,files[name].open("xb") as small:
                for i,line in enumerate(original):
                    if i in ids:
                        remap[name][i]=len(remap[name])
                        small.write(line)
            check(set(remap[name])==ids,"missing optimizer record")
        lock=sha(src.root/"manifest.json")
        model=Trainer(a,src,paths,models,(files,remap))
        initial=tensor_sha(model.model)
        teacher_hashes={k:tensor_sha(v) for k,v in model.models.items() if k!="student"}
        print("loaded verified S and three teachers",flush=True)
        with patch.object(visit_premise_loss,"side_loss",side_effect=AssertionError("zero arm called premise loss")):
            picks,scenes,zero=model.update(1,0.,True)
        check(zero["native_gradient_sha256"]==zero["applied_gradient_sha256"] and not zero["aux_ids"] and
              zero["unweighted_premise_ce"] is None,"zero did not bypass all premise gradients")
        check(zero["teacher_total_tokens"]==ref["teacher_masks"] and zero["teacher_correct_tokens"]==ref["teacher_correct_tokens"],
              "frozen S first update teacher token masks differ")
        for key,v in zero["native_terms"].items():
            if key!="graph":
                check(abs(v-ref["loss_terms"][key])<2e-6,"original S teacher loss term drift: "+key)
        zero_sha=tensor_sha(model.model)
        check(initial!=zero_sha,"Adam did not update student")
        # Reset to true parent and *fresh* Adam. Reuse the frozen teachers and packed true rows.
        c,v,w=model.tg.read_checkpoint(models["student"])
        model.model.load_flat(w)
        del w
        model.opt=torch.optim.Adam(model.model.parameters(),lr=1e-5,betas=(.9,.999),eps=1e-8)
        trace=Trace(model.aux,.25)
        picks,scenes,one=model.update(1,.25,True)
        trace.add(1,picks,scenes,one)
        check(one["native_terms"]==zero["native_terms"] and one["native_gradient_sha256"]==zero["applied_gradient_sha256"]
              and one["applied_gradient_sha256"]!=zero["applied_gradient_sha256"],"first update factor isolation failed")
        side=save_snapshot(tmp/"step1",model,trace,lock,export=False)
        print("real step1 and Adam snapshot saved",flush=True)
        picks,scenes,two=model.update(2,.25,True)
        trace.add(2,picks,scenes,two)
        expected=(tensor_sha(model.model),adam_sha(model),trace.snapshot())
        restored=Trace(model.aux,.25)
        load_snapshot(tmp/"step1",model,restored,lock,1)
        picks,scenes,resumed=model.update(2,.25,True)
        restored.add(2,picks,scenes,resumed)
        check((tensor_sha(model.model),adam_sha(model),restored.snapshot())==expected,"uninterrupted vs resumed differs")
        check(teacher_hashes=={k:tensor_sha(v) for k,v in model.models.items() if k!="student"} and
              all(p.grad is None for k,v in model.models.items() if k!="student" for p in v.parameters()),"teacher changed")
        try:
            load_snapshot(tmp/"step1",model,Trace(model.aux,.25),"0"*64,1)
        except ValueError:
            pass
        else:
            raise AssertionError("wrong course identity accepted")
        with (tmp/"step1/physical.bin").open("r+b") as f:
            f.write(b"\xff")
        try:
            load_snapshot(tmp/"step1",model,Trace(model.aux,.25),lock,1)
        except ValueError:
            pass
        else:
            raise AssertionError("corrupt optimizer prefix accepted")
    result={"deployment":False,"ephemeral_cpu_only":True,"started_at":started,"finished_at":now(),
            "model_sha256":src.manifest["parent"]["checkpoint_sha256"],"teacher_sha256":src.manifest["teacher_sha256"],
            "source_sha256":src.manifest["files"]["train.jsonl"],"torch":str(torch.__version__),
            "original_120_first_teacher_terms_reference_sha256":sha(PREM.parent/"real-S1024-weight-0.json"),
            "cpu_threads":2,"float32_cpu_budgets":[1400,800000],"cuda_bf16_budgets":[9000,10000000],
            "first_zero":zero,"first_quarter":one,"second_quarter_continuous":two,
            "second_quarter_restored":resumed,"uninterrupted_vs_restored_all_parameter_bytes_equal":True,
            "uninterrupted_vs_restored_all_adam_tensor_bytes_equal":True,"optimizer_prefix_tamper_rejected":True,
            "changed_course_rejected":True,"teachers_unchanged":True,"initial_tensor_sha256":initial,
            "zero_step1_tensor_sha256":zero_sha,"quarter_step2_tensor_sha256":expected[0],
            "quarter_step2_adam_sha256":expected[1],"exposure":expected[2],
            "tested_worker_sha256":sha(Path(__file__).with_name("train_diverse_dag_stage.py")),
            "frozen_math_sha256":{x.__name__:sha(Path(x.__file__)) for x in
            (model.tg,model.g,model.native,visit_premise_loss)}}
    write(RELEASE/"real-two-step-resume.json",result)
    print("real-two-step proof",sha(RELEASE/"real-two-step-resume.json"),flush=True)

if __name__=="__main__":
    run()
