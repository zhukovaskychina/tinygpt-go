"""Training-only source-character cross entropy through one existing attention head's V/O path."""
from contextlib import ExitStack
import math
from pathlib import Path

import name_attention_objective as qk
from train_binding_course import loss_sum


def value_logits(model, block, head, values):
    """Project source head values to vocabulary logits using only native parameters."""
    import torch
    import torch.nn.functional as F
    from torch_gpt import LN_EPS
    if block.out.bias is not None:
        raise ValueError("a shared output-projection bias cannot be attributed to one head")
    start=head*block.width
    if not 0<=head<block.heads or values.shape[-1]!=block.width:
        raise ValueError("invalid source head geometry")
    dtype=torch.float64 if values.dtype==torch.float64 else torch.float32
    with torch.autocast(values.device.type,enabled=False):
        # Linear.weight is [output,input]. No other heads and no residual are used.
        residual=F.linear(values.to(dtype),block.out.weight[:,start:start+block.width].to(dtype))
        normalized=F.layer_norm(residual,(residual.shape[-1],),model.final_gamma.to(dtype),model.final_beta.to(dtype),LN_EPS)
        bias=model.head.bias
        return F.linear(normalized,model.head.weight.to(dtype),None if bias is None else bias.to(dtype))


def occurrence_indices(samples, targets):
    """One source position per character per complete mention; each eligible row has total weight 1."""
    rows,positions,labels,weights=[],[],[],[]
    for row,(first,width,keys,starts) in targets:
        src,idx=samples[row]
        origin=src.offsets[idx]
        if (not starts or len(set(starts))!=len(starts) or not width or max(keys)>=first or
                any(p+j not in keys for p in starts for j in range(width))):
            raise ValueError("invalid or overlapping-source alignment")
        for j in range(width):
            label=src.ids[origin+first+j+1]
            for pos in starts:
                if src.ids[origin+pos+j]!=label:
                    raise ValueError("source token differs from teacher-forced gold")
                rows.append(row)
                positions.append(pos+j)
                labels.append(label)
                weights.append(1/(len(starts)*width))
    return rows,positions,labels,weights


def identity_loss(torch,model,block,head,projection,samples,targets):
    rows,positions,labels,weights=occurrence_indices(samples,targets)
    s=head*block.width
    device=projection.device
    rows=torch.as_tensor(rows,device=device)
    positions=torch.as_tensor(positions,device=device)
    logits=value_logits(model,block,head,projection[rows,positions,s:s+block.width])
    ce=torch.nn.functional.cross_entropy(logits,torch.as_tensor(labels,device=device),reduction="none")
    return (ce*torch.as_tensor(weights,device=device,dtype=ce.dtype)).sum()


class Objective(qk.Objective):
    def __init__(self, attention_weight, value_weight, lm_weight, layer, head):
        super().__init__(attention_weight,layer,head)
        self.value_weight,self.lm_weight=value_weight,lm_weight
        self.value_sum=None
        self.value_rows,self.value_chars,self.value_occurrences=0,0,0

    def loss_sum(self,torch,model,samples,device,eos):
        targets=[]
        for row,(src,idx) in enumerate(samples):
            index=getattr(src,"name_alignment",None)
            if index is not None and (item:=index.get(idx)) is not None:
                targets.append((row,item))
        cap={}
        block=model.blocks[self.layer]
        def capture(name):
            def hook(module,args,output):
                cap[name]=output
            return hook
        with ExitStack() as hooks:
            if self.weight and targets:
                for name in ("q","k"):
                    hooks.enter_context(getattr(block,name).register_forward_hook(capture(name)))
            if self.value_weight and targets:
                hooks.enter_context(block.v.register_forward_hook(capture("v")))
            lm=loss_sum(torch,model,samples,device,eos)
        self.record_lm(lm,len(samples))
        # Keep a differentiable zero even for a replay-only microbatch in an auxiliary-only ablation.
        total=lm if self.lm_weight else lm*0
        chars=sum(t[1] for _,t in targets)
        if targets and self.weight:
            aux=qk.marginal_loss(torch,cap,block,self.head,targets)
            total=total+self.weight*aux
            self.used_rows+=len(targets)
            self.used_chars+=chars
            self.accumulated=aux.detach() if self.accumulated is None else self.accumulated+aux.detach()
        if targets and self.value_weight:
            val=identity_loss(torch,model,block,self.head,cap["v"],samples,targets)
            total=total+self.value_weight*val
            self.value_rows+=len(targets)
            self.value_chars+=chars
            self.value_occurrences+=sum(t[1]*len(t[3]) for _,t in targets)
            self.value_sum=val.detach() if self.value_sum is None else self.value_sum+val.detach()
        return total

    def statistics(self):
        return {**super().statistics(),"value_rows_consumed":self.value_rows,"value_characters_consumed":self.value_chars,
                "value_character_mentions_consumed":self.value_occurrences,
                "value_mean_full_vocab_ce_per_eligible_row":self.value_sum.item()/self.value_rows if self.value_rows else None}


def add_arguments(parser):
    qk.add_arguments(parser)
    parser.add_argument("--value-identity-weight",type=float,default=0.)
    parser.add_argument("--lm-weight",type=int,choices=(0,1),default=1,help="0 for isolated auxiliary ablations")


def configuration(a):
    return {**qk.configuration(a),"value_identity_weight":a.value_identity_weight,"lm_weight":a.lm_weight,
            "value_readout":"native V head -> matching O columns -> native learned final LN -> full native vocabulary head",
            "value_objective":"full-vocab gold CE; uniform over complete mentions, then characters, divided by total optimizer batch",
            "loss_reporting":"LM, QK and value terms logged unweighted; optimized sum uses configured coefficients"}


def source_files():
    return {**qk.source_files(),"value_objective":Path(__file__),"value_entry":Path(__file__).with_name("train_name_value.py")}


def create(a,parser):
    if any(not math.isfinite(w) or w<0 for w in (a.value_identity_weight,a.attention_align_weight)):
        parser.error("both auxiliary weights must be finite and nonnegative")
    if not a.lm_weight and not (a.value_identity_weight or a.attention_align_weight):
        parser.error("at least one loss must be active")
    if not a.value_identity_weight and a.lm_weight:
        return qk.create(a,parser)
    return Objective(a.attention_align_weight,a.value_identity_weight,a.lm_weight,a.attention_align_layer,a.attention_align_head)
