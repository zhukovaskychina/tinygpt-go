"""Bind an optional Q/K identity objective to the frozen small-course training function."""
from pathlib import Path
from types import FunctionType

import query_name_qk_loss as identity

LAYER=3
HEAD=8
GRAPH_ROWS=24
ANCHORS=48


def fit(a,reg,eligible,callback,h,proof):
    import train_small_graph as standard
    import torch
    weight=reg["query_name_qk"]["weight"]
    index=None
    measured=None
    calls=0
    def setup(*args):
        nonlocal index
        out=standard.setup_graphs(*args)
        if weight:
            from torch_train import PREFIX
            import json
            prefix=PREFIX.format(**json.loads(a.persona.read_bytes()))
            index=identity.training_index(Path(reg["sources"]["triad"]),a.triad/"manifest.json",args[3],prefix)
            if any(len(pair)!=2 or any(t.entity<0 or len(t.mentions)<2 or not t.mentions[t.entity] for t in pair) for pair in index):
                raise ValueError("a supervised source row lacks a distinct pair of causal identity anchors")
        return out
    def graph_loss(torch_arg,g,model,mb,device,eos,target):
        nonlocal measured,calls
        def original():
            return standard.graph_loss(torch_arg,g,model,mb,device,eos,target)
        if not weight:
            return original()
        annotations=[index[i] for _,i in mb]
        loss,stats=identity.graph_microbatch_loss(original,model,LAYER,HEAD,annotations,weight,GRAPH_ROWS)
        batch_statistics=torch.stack([stats[k].to(torch.float64) for k in ("sum_nll","rows","queries","missing","no_competitor","invalid_query")])
        if measured is None:
            measured=batch_statistics
        else:
            measured.add_(batch_statistics)
        calls+=1
        return loss
    def on_snapshot(step,checkpoint,side):
        if weight:
            nll,rows,queries,missing,alone,bad=measured.cpu().tolist()
            if (rows,queries,missing,alone,bad)!=(GRAPH_ROWS*step,ANCHORS*step,0,0,0):
                raise ValueError("actual auxiliary population differs from 24 rows and 48 anchors per update")
            telemetry={"supervised_rows":int(rows),"supervised_anchors":int(queries),"missing":int(missing),
                       "no_competitor":int(alone),"invalid_query":int(bad),"microbatches":calls,
                       "sum_row_mean_nll":nll,"mean_identity_ce":nll/rows}
        else:
            telemetry={"supervised_rows":0,"supervised_anchors":0,"microbatches":0}
        folder=a.out/"qk-exposure"
        folder.mkdir(exist_ok=True)
        h.save(folder/f"step-{step}.json",dict(step=step,checkpoint_sha256=side["checkpoint_sha256"],
               weight=weight,layer_zero_based=LAYER,head_zero_based=HEAD,**telemetry))
        return callback(step,checkpoint,side)
    # Only these two global lookups are rebound on a private function instance. The module used by
    # the control arm, the old 120-row objective, Adam state, numerical order and samplers are shared verbatim.
    native=standard.fit
    bound=FunctionType(native.__code__,{**native.__globals__,"setup_graphs":setup,"graph_loss":graph_loss},
                       native.__name__,native.__defaults__,native.__closure__)
    return bound(a,reg,eligible,on_snapshot,h,proof)
