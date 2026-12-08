"""Select a middle native head on verified training strings and backpropagate once without updating a checkpoint."""
import argparse
from collections import defaultdict
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import sys

from verify_role_expansion import DIAG,ROOT,read,records,require,sha
import query_name_qk_loss as obj
import torch

MODEL=ROOT/"out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-025654-anchored-role-repair-1024.json"
BASE="8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"
PERSONA=ROOT/"out/small-query-triad-release-20261202-v1/extracted/persona.json"
SEED="middle-qk-native-identities-20261202-v1"


def digest_tensor(weights):
    h=hashlib.sha256()
    for param in weights:
        h.update(param.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def split_scenes(rows):
    grouped=defaultdict(lambda:defaultdict(list))
    for i,r in enumerate(rows):
        grouped[r["stage"]][r["scene"]].append(i)
    calibration=[]
    lists={}
    test=[]
    for stage in ("direct","turn","rewire"):
        order=sorted(grouped[stage],key=lambda name:hashlib.sha256((SEED+"/"+name).encode()).digest())
        lists[stage]=order[:4]
        for name in lists[stage]:
            calibration.extend(grouped[stage][name])
        if stage in ("direct","turn"):
            test.extend(grouped[stage][order[4]])
    require(len(calibration)==144 and len(test)==24 and not set(calibration)&set(test),"invalid source partitions")
    return calibration,test,lists


def select_middle(model,rows,targets,calibration,enc,prefix,tg):
    # Only the printed prompt is encoded here. Gold answer tokens do not enter any calibration forward.
    total=defaultdict(float)
    layers=obj.middle_layers(model)
    with torch.inference_mode():
        for offset in range(0,len(calibration),12):
            ix=calibration[offset:offset+12]
            ids=[[tg.BOS]+enc.encode(prefix+"问："+rows[i]["messages"][0]["content"]) for i in ix]
            width=max(map(len,ids))
            tokens=torch.tensor([s+[tg.EOS]*(width-len(s)) for s in ids])
            with ExitStack() as stack:
                captures={l:stack.enter_context(obj.capture_native(model.blocks[l])) for l in layers}
                model(tokens)
            for l,kv in captures.items():
                for h in range(model.blocks[l].heads):
                    loss,stats=obj.row_sum(kv["q"],kv["k"],h,model.blocks[l].heads,[targets[i] for i in ix])
                    require(int(stats["queries"])==2*len(ix),"training identities missing on selection")
                    total[l,h]+=float(loss)
    winner=min(total,key=lambda key:(total[key],key))
    return winner,{f"{l}/{h}":v/len(calibration) for (l,h),v in sorted(total.items())}


def verify(a):
    import train_binding_course as course
    from train_anchored_graph import graph_loss
    sys.path.insert(0,str(a.tools.resolve()))
    import torch_gpt as tg
    import torch_train as tt
    torch.set_num_threads(a.threads)
    torch.manual_seed(42)
    torch.use_deterministic_algorithms(True)
    require(sha(a.model)==BASE and sha(a.pack/"train.jsonl")=="74cd7d59f4463eed8e10bef8e3d41c0296b45dfe4a6c7ffb9052234b5ca3573f",
            "fixture requires registered S1024 and v1 train source")
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).eval()
    model.load_flat(flat)
    del flat
    before=digest_tensor(model.parameters())
    enc=tg.Encoder(vocab)
    prefix=tt.PREFIX.format(**read(a.persona))
    src=a.pack/"train.jsonl"
    rows=list(records(src))
    targets=obj.training_index(src,a.pack/"manifest.json",enc,prefix)
    cal,fixture,scene_ids=split_scenes(rows)
    selected,table=select_middle(model,rows,targets,cal,enc,prefix,tg)
    layer,head=selected
    print("training-source-only middle head",selected,"CE",table[f"{layer}/{head}"],flush=True)
    block=model.blocks[layer]
    corpus=course.Corpus(src,enc,prefix,tt.encode_row,cfg["context"])
    params={}
    details=[]
    ns=[]
    for i in fixture:
        r=rows[i]
        # Original LM scoring retains its answer/EOS targets; identity targets never consume this gold.
        col=len([tg.BOS]+enc.encode(prefix+"问："+r["question"]+"\n答：答案："))-1
        first=enc.encode(r["answer"])[0]
        require(corpus.ids[corpus.offsets[i]+col+1]==first,"native first-answer offset differs")
        params[i]=(col,first,r["answer"])
        details.append(dict(id=r["id"],physical_row=i,query_anchors=[x.query for x in targets[i]],
                       target_entities=[x.entity for x in targets[i]],fact_entity_ends=targets[i][0].mentions))
        ns.append((corpus,i))
    original=lambda:graph_loss(torch,course,model,ns,"cpu",tg.EOS,params)
    labels=[targets[i] for i in fixture]
    with torch.no_grad():
        reference=original()
        zero,no_stats=obj.graph_microbatch_loss(original,model,layer,head,labels,0)
    require(float(reference)==float(zero) and no_stats is None,"zero weight changed native graph forward")
    with obj.capture_native(block) as kv:
        base=original()
    require(float(base.detach())==float(reference),"Q/K capture changed the native forward")
    summed,stats=obj.row_sum(kv["q"],kv["k"],head,block.heads,labels)
    aux=summed/24
    qgrad,kgrad,token,after=torch.autograd.grad(aux,(block.q.weight,block.k.weight,model.token.weight,model.head.weight),
                                                allow_unused=True)
    require(after is None and all(torch.isfinite(x).all() and x.norm()>0 for x in (qgrad,kgrad,token)),
            "missing upstream gradient or gradient through final LM head")
    expected=torch.arange(model.cfg["dim"])//block.width==head
    require(torch.count_nonzero(qgrad[~expected])==torch.count_nonzero(kgrad[~expected])==0,"gradient in other head projection rows")
    # Verify a directional derivative reducing only the temporary captured Q/K activations.
    rawq=kv["q"].detach().requires_grad_()
    rawk=kv["k"].detach().requires_grad_()
    activation_loss=obj.row_sum(rawq,rawk,head,block.heads,labels)[0]/24
    dq,dk=torch.autograd.grad(activation_loss,(rawq,rawk))
    with torch.no_grad():
        scratch=float(obj.row_sum(rawq-dq*.1,rawk-dk*.1,head,block.heads,labels)[0]/24)
        require(scratch<float(aux.detach()),"negative read-only activation gradient failed local descent check")
        combined,checkstats=obj.graph_microbatch_loss(original,model,layer,head,labels,.1)
    require(torch.allclose(combined,reference+.1*aux.detach(),atol=1e-7,rtol=1e-6),"graph-loss integration differs")
    require(digest_tensor(model.parameters())==before and sha(a.model)==BASE,"fixture modified ordinary model or checkpoint")
    return dict(schema="query-name-qk-readonly-native-v1",deployment=False,optimizer_updates=0,device="cpu",
                torch_version=str(torch.__version__),threads=a.threads,model_sha256=BASE,parameter_tensor_sha256_before_after=before,
                train_sha256=sha(src),manifest_sha256=sha(a.pack/"manifest.json"),persona_sha256=sha(a.persona),
                selection_metric="mean row identity NLL; each entity averaged over mentions; ties lexicographic layer/head",
                selected_zero_based=dict(layer=layer,head=head),middle_layers_zero_based=list(obj.middle_layers(model)),
                selected_input_rows=len(cal),unique_selection_scenes=scene_ids,selection_rows_physical_zero_based=cal,
                selection_two_anchors_per_row=2,all_training_selection_heads=table,validation_training_rows=len(fixture),
                verification_rows=details,validity={k:int(v) for k,v in stats.items()},
                true_fixture=dict(ordinary_graph_loss_fraction_144_including_native_first_CE=float(reference),
                    conditional_identity_CE=float(aux.detach()),q_projection_gradient_norm=float(qgrad.norm()),
                    k_projection_gradient_norm=float(kgrad.norm()),upstream_token_embedding_grad_norm=float(token.norm()),
                    other_projection_rows_nonzero=0,final_lm_head_receives_aux_gradient=False,
                    diagnostic_only_activation_step=.1,scratch_activation_identity_CE_after_descent=scratch,
                    original_loss_at_weight_zero=float(zero),original_plus_point_one_for_arithmetic_check=float(combined),
                    summed_aux_before_dividing_by_24=float(checkstats["sum_nll"])),
                source_files={p.name:sha(p) for p in (Path(__file__),Path(obj.__file__),Path(course.__file__),
                     ROOT/"scripts/train_anchored_graph.py",Path(tg.__file__),Path(tt.__file__))})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",type=Path,default=MODEL)
    p.add_argument("--pack",type=Path,default=DIAG/"small-query-triad-v1")
    p.add_argument("--persona",type=Path,default=PERSONA)
    p.add_argument("--tools",type=Path,default=ROOT/"tools")
    p.add_argument("--threads",type=int,default=3)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=verify(a)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write("\n")
    print(json.dumps(result["true_fixture"]),flush=True)
