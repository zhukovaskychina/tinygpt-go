"""Optional per-row answer, critical-slot and boundary objectives for training."""
import math


def row_objective(torch,logits,targets,mask,aux,stop,aux_weight,
                  critical=None,critical_weight=0.,stop_weight=0.):
    import torch.nn.functional as F
    weights=(aux_weight,critical_weight,stop_weight)
    if any(not math.isfinite(w) or w<0 for w in weights):
        raise ValueError('finite nonnegative auxiliary weights required')
    critical=torch.zeros_like(mask) if critical is None else critical
    for selected in (aux,stop,critical):
        if selected.shape!=mask.shape or torch.any(selected & ~mask):
            raise ValueError('auxiliary supervision outside actual assistant targets')
    ce=F.cross_entropy(logits.transpose(1,2),targets,reduction='none')
    count=mask.sum(1);acount=aux.sum(1);scount=stop.sum(1);kcount=critical.sum(1)
    if torch.any(count==0):raise ValueError('row has no supervised target')
    base=(ce*mask).sum(1)/count
    answer=(ce*aux).sum(1)/acount.clamp_min(1)
    stopce=(ce*stop).sum(1)/scount.clamp_min(1)
    keyce=(ce*critical).sum(1)/kcount.clamp_min(1)
    wa=aux_weight*(acount>0).to(ce.dtype)
    ws=stop_weight*(scount>0).to(ce.dtype)
    wk=critical_weight*(kcount>0).to(ce.dtype)
    divisor=1+wa+ws+wk
    objective=(base+wa*answer+ws*stopce+wk*keyce)/divisor
    return objective,dict(ce=base,aux=answer,aux_rows=acount>0,stop_ce=stopce,
        critical_ce=keyce,supervised_tokens=count,answer_tokens=acount,
        stop_tokens=scount,critical_tokens=kcount,
        stop_correct=((logits.argmax(-1)==targets)*stop).sum(1),
        ce_coefficient=1/divisor,aux_coefficient=wa/divisor,
        stop_coefficient=ws/divisor,critical_coefficient=wk/divisor)
