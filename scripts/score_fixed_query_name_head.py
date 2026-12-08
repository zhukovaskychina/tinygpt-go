"""Offline measurement of a preselected native Q/K head on complete opened equal-degree queries."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys

from probe_equal_degree_name_attention import parse,sha
from query_name_qk_loss import capture_native
import torch

LAYER=3
HEAD=8


def write(path,data):
    with path.open("x",encoding="utf8",newline="\n") as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")


def measure(batch,model,enc,prefix,tg,device):
    parsed=[parse(r,1+len(prefix)) for r in batch]
    ids=[[tg.BOS]+enc.encode(prefix+r["question"]) for r in batch]
    width=max(map(len,ids))
    tokens=torch.tensor([v+[tg.EOS]*(width-len(v)) for v in ids],device=device)
    block=model.blocks[LAYER]
    with capture_native(block) as kv:
        model(tokens)
    sl=slice(HEAD*block.width,(HEAD+1)*block.width)
    batch_idx=torch.arange(len(batch),device=device)
    qpos=torch.tensor([v[1] for v in parsed],device=device)
    q=kv["q"][batch_idx[:,None],qpos,sl].float()
    k=kv["k"][:,:,sl].float()
    native_logits=torch.einsum("bqw,btw->bqt",q,k)*block.scale
    native_logits=native_logits.masked_fill(torch.arange(width,device=device)[None,None,:]>qpos[:,:,None],float("-inf"))
    native_prob=native_logits.softmax(-1)
    for i,(r,annotation) in enumerate(zip(batch,parsed)):
        positions,_,gold,names=annotation
        ix=torch.tensor(positions,device=device)
        if ix.shape!=(len(names),2) or int(ix.max())>=int(qpos[i].min()):
            raise ValueError("expected two prior complete mentions per name")
        # Every name appears twice here; averaging native probability per occurrence
        # and normalizing over names matches the training objective exactly.
        score=native_logits[i,:,ix].logsumexp(-1)-torch.log(torch.tensor(2.,device=device))
        conditional=score.log_softmax(-1)
        gt=torch.tensor(gold,device=device)
        z=torch.arange(2,device=device)
        guess=score.argmax(-1)
        mass=native_prob[i,:,ix].sum(-1)[z,gt]
        out={k:r[k] for k in ("id","scene","stage","cohort","representation","cell","world","width","question")}
        out.update(gold=[names[j] for j in gold],retrieved=[names[j] for j in guess.tolist()],
                   right=(gt==guess).tolist(),gold_identity_ce=(-conditional[z,gt]).tolist(),
                   gold_native_mass=mass.tolist(),names=names,middle_native_layer_zero_based=LAYER,head_zero_based=HEAD)
        yield out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("model","tools","pack","persona","out"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--device",default="cpu")
    p.add_argument("--cpu-threads",type=int,default=3)
    a=p.parse_args()
    src=a.pack/"open.jsonl"
    mf=a.pack/"manifest.json"
    if sha(src)!=json.loads(mf.read_bytes())["files"]["open.jsonl"]["sha256"] or a.batch_size<=0:
        raise ValueError("wrong registered full opened panel")
    rows=[json.loads(line) for line in src.read_bytes().splitlines()]
    if len(rows)!=960 or len({r["id"] for r in rows})!=960:
        raise ValueError("incomplete opened equal-degree cases")
    sys.path.insert(0,str(a.tools.resolve()))
    import torch_gpt as tg
    import torch_train as tt
    if a.cpu_threads:
        torch.set_num_threads(a.cpu_threads)
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    if (cfg["layers"],cfg["heads"])!=(9,12) or cfg.get("alibi"):
        raise ValueError("head registration requires the ordinary 9x12 absolute-position model")
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc=tg.Encoder(vocab)
    prefix=tt.PREFIX.format(**json.loads(a.persona.read_bytes()))+"问："
    a.out.mkdir(parents=True,exist_ok=False)
    write(a.out/"inputs.json",dict(model=sha(a.model),cases=sha(src),manifest=sha(mf),persona=sha(a.persona),
          scorer=sha(Path(__file__)),torch_gpt=sha(tg.__file__),torch_train=sha(tt.__file__),device=a.device,
          fixed_layer_zero_based=LAYER,fixed_head_zero_based=HEAD,full_panel=True,rows=960,torch_version=str(torch.__version__)))
    buckets=defaultdict(Counter)
    with (a.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as f,torch.inference_mode():
        for off in range(0,len(rows),a.batch_size):
            for r in measure(rows[off:off+a.batch_size],model,enc,prefix,tg,a.device):
                f.write(json.dumps(r,ensure_ascii=False)+"\n")
                for tag in ("all",r["stage"],r["stage"]+"/"+r["cohort"]):
                    buckets[tag].update(rows=1,anchors=2,correct=sum(r["right"]),both=int(all(r["right"])),
                                        sum_ce=sum(r["gold_identity_ce"]),sum_native_gold_mass=sum(r["gold_native_mass"]))
    report={}
    for key,x in buckets.items():
        report[key]=dict(questions=x["rows"],anchors=x["anchors"],names_correct=x["correct"],both_names_correct=x["both"],
                         mean_entity_balanced_conditional_ce=x["sum_ce"]/x["anchors"],
                         mean_full_attention_mass_on_gold_mentions=x["sum_native_gold_mass"]/x["anchors"])
    write(a.out/"summary.json",dict(groups=report,full_panel=True,raw_sha256=sha(a.out/"raw.jsonl")))
    print(json.dumps(report["all"]))


if __name__=="__main__":
    main()
