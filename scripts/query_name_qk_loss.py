"""Training-only identity NLL on native middle-block Q/K at end-of-name tokens."""
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import re

import torch

INTRO="请根据已知信息回答。"
ENTITY=r"[^比大小，。：？\s]+"
FACT=re.compile(f"({ENTITY})比({ENTITY})[大小]。")
ASK=re.compile(f"({ENTITY})比({ENTITY})[大小]吗？")


@dataclass(frozen=True)
class Anchor:
    query:int
    entity:int                 # -1 for an unmentioned query entity
    mentions:tuple             # per evidence entity, token indices of each mention's last character


def align_question(question,prefix,encoder,full_ids):
    """Match whole printed entity strings offline. Neither the facts' signs nor the answer enter the target."""
    if not question.startswith(INTRO):
        raise ValueError("expected short, untagged training comparison")
    prompt=encoder.encode(prefix+"问：")
    start=1+len(prompt)
    encoded=encoder.encode(question)
    if len(encoded)!=len(question) or list(full_ids[:start+len(question)])!=[0]+prompt+encoded:
        raise ValueError("training token sequence/offsets do not match the character tokenizer")
    end=len(INTRO)
    names=defaultdict(list)
    while m:=FACT.match(question,end):
        for k in (1,2):
            names[m[k]].append(start+m.end(k)-1)
        end=m.end()
    ask=ASK.fullmatch(question,end)
    if not ask or not names:
        raise ValueError("unparsed query or missing fact section")
    entities=tuple(sorted(names))
    candidates=tuple(tuple(names[name]) for name in entities)
    seen=set()
    result=[]
    for k in (1,2):
        if ask[k] in seen:
            continue
        seen.add(ask[k])
        idx=entities.index(ask[k]) if ask[k] in names else -1
        result.append(Anchor(start+ask.end(k)-1,idx,candidates))
    return tuple(result)


def training_index(source,manifest,encoder,prefix):
    """Return physical-row annotations only from a byte-verified training source."""
    import hashlib
    source=Path(source)
    spec=json.loads(Path(manifest).read_bytes())
    if spec["schema"] not in ("small-query-triad-v1","small-query-equal-degree-v1") or source.name!="train.jsonl":
        raise ValueError("query alignment expects a registered small-course training file")
    with source.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=spec["files"]["train.jsonl"]["sha256"]:
            raise ValueError("training input digest differs")
        f.seek(0)
        aligned=[]
        for raw in f:
            row=json.loads(raw)
            q=row["messages"][0]["content"]
            if row["cohort"]!="train_source" or row["question"]!=q:
                raise ValueError("unexpected row in training source")
            prompt=[0]+encoder.encode(prefix+"问："+q)
            aligned.append(align_question(q,prefix,encoder,prompt))
    if len(aligned)!=spec["files"]["train.jsonl"]["rows"]:
        raise ValueError("incomplete training index")
    return aligned


@contextmanager
def capture_native(block):
    saved={}
    def hook(key):
        def remember(module,args,output):
            if key in saved:
                raise ValueError("expected exactly one native student forward per capture")
            saved[key]=output
        return remember
    with block.q.register_forward_hook(hook("q")),block.k.register_forward_hook(hook("k")):
        yield saved


def middle_layers(model):
    count=len(model.blocks)
    mid=tuple(range(max(1,count//3),(2*count+2)//3))
    if not mid:
        raise ValueError("model needs a contextual block before the supervised middle block")
    return mid


def row_sum(q,k,head,heads,targets,valid_tokens=None):
    """Sum of row means of entity-balanced conditional identity CE. The caller divides once across microbatches.

    One source name receives logmeanexp over its visible mention scores. A row averages its
    distinct query entities with at least one matching and one competing evidence entity.
    The denominator contains only evidence entities. Values and output projections are untouched.
    """
    if q.shape!=k.shape or q.ndim!=3 or q.size(0)!=len(targets) or q.size(2)%heads or not 0<=head<heads:
        raise ValueError("shape/head contract")
    b,t,d=q.shape
    if valid_tokens is not None and (valid_tokens.shape!=(b,t) or valid_tokens.dtype!=torch.bool):
        raise ValueError("token validity must match the native batch")
    anchors=[(row,tar) for row,items in enumerate(targets) for tar in items]
    if not anchors:
        zero=q.reshape(-1)[:0].sum()+k.reshape(-1)[:0].sum()
        return zero,dict(rows=0,queries=0,missing=0,no_competitor=0,invalid_query=0)
    ents=max(1,max(len(v.mentions) for _,v in anchors))
    occurs=max(1,max((len(w) for _,v in anchors for w in v.mentions),default=0))
    positions=[[[ -1 for _ in range(occurs)] for _ in range(ents)] for _ in anchors]
    for i,(_,a) in enumerate(anchors):
        if not -1<=a.entity<len(a.mentions):
            raise ValueError("missing gold must be marked -1")
        for j,mentions in enumerate(a.mentions):
            if len(set(mentions))!=len(mentions):
                raise ValueError("duplicate token in one evidence entity")
            positions[i][j][:len(mentions)]=mentions
    device=q.device
    idx=torch.tensor(positions,device=device)
    ids=torch.tensor([r for r,_ in anchors],device=device)
    query=torch.tensor([a.query for _,a in anchors],device=device)
    gold=torch.tensor([a.entity for _,a in anchors],device=device)
    allowed_query=(query>=0)&(query<t)
    allowed=(idx>=0)&(idx<t)&(idx<query[:,None,None])
    ix=idx.clamp(0,t-1)
    qi=query.clamp(0,t-1)
    if valid_tokens is not None:
        allowed_query=allowed_query&valid_tokens[ids,qi]
        allowed=allowed&valid_tokens[ids[:,None,None],ix]
    width=d//heads
    sl=slice(head*width,(head+1)*width)
    dtype=torch.float64 if q.dtype==torch.float64 else torch.float32
    qq=q[ids,qi,sl].to(dtype)
    kk=k[ids[:,None,None],ix,sl].to(dtype)
    logits=(qq[:,None,None,:]*kk).sum(-1)*width**-.5
    floor=torch.finfo(dtype).min
    count=allowed.sum(-1)
    visible=count>0
    entity_logits=logits.masked_fill(~allowed,floor).logsumexp(-1)-count.clamp_min(1).to(dtype).log()
    entity_logits=entity_logits.masked_fill(~visible,floor)
    target=gold.clamp_min(0)
    present=(gold>=0)&visible.gather(1,target[:,None]).squeeze(1)
    contrast=visible.sum(1)>=2
    eligible=allowed_query&present&contrast
    nll=torch.nn.functional.cross_entropy(entity_logits,target,reduction="none")
    weighted=torch.where(eligible,nll,0.)
    sums=torch.zeros(b,dtype=dtype,device=device).scatter_add(0,ids,weighted)
    counts=torch.zeros_like(sums).scatter_add(0,ids,eligible.to(dtype))
    stats=dict(rows=(counts>0).sum().detach(),queries=eligible.sum().detach(),
               missing=(allowed_query&~present).sum().detach(),no_competitor=(allowed_query&present&~contrast).sum().detach(),
               invalid_query=(~allowed_query).sum().detach())
    return (sums/counts.clamp_min(1)).sum(),stats


def graph_microbatch_loss(native_forward,model,layer,head,targets,weight,scheduled=24):
    """Add identity supervision to an already-normalized native graph microbatch. Zero follows exactly the original path."""
    import math
    if not math.isfinite(weight) or weight<0 or scheduled<=0:
        raise ValueError("invalid identity objective weight or graph-row denominator")
    if weight==0:
        return native_forward(),None
    if layer not in middle_layers(model):
        raise ValueError("use a preselected contextual middle layer")
    block=model.blocks[layer]
    with capture_native(block) as captured:
        native=native_forward()
    auxiliary,stats=row_sum(captured["q"],captured["k"],head,block.heads,targets)
    stats["sum_nll"]=auxiliary.detach()
    return native+weight*auxiliary/scheduled,stats
