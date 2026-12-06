"""One complete finite pass; source weights are preserved over optimizer updates.

Each of S updates accumulates a SUM of weighted row losses. Coefficient S*w/n
means their arithmetic mean is exactly sum_source w*mean_source(row_loss).
This is an epoch accounting identity, not a claim about realized gradients or
Adam trajectories. A rare source need not occur in every individual update.
"""
import math
import random

MODE='complete-pass-weighted-v1'


def make_plan(inventory,weights,batch,steps=None):
    if not inventory or set(inventory)!=set(weights):raise ValueError('source keys differ')
    if any(type(n)!=int or n<1 for n in inventory.values()):raise ValueError('positive row counts required')
    if type(batch)!=int or batch<1:raise ValueError('positive effective batch required')
    if any(type(w) not in (int,float) or not math.isfinite(w) or w<=0 for w in weights.values()) or not math.isclose(sum(weights.values()),1,rel_tol=0,abs_tol=1e-12):raise ValueError('positive weights must sum to one')
    total=sum(inventory.values());count=(total+batch-1)//batch
    if steps is not None and (type(steps)!=int or steps!=count):raise ValueError('one pass requires exactly ceil(total_rows/effective_batch) updates')
    return dict(mode=MODE,schema='complete-pass-schedule-v1',batch=batch,steps=count,
        total_rows=total,last_batch_rows=total-batch*(count-1),resume_supported=False,
        quotas=None,feasible_steps=[count,count],pool_weights=dict(weights),
        row_coefficients={k:count*weights[k]/n for k,n in inventory.items()},
        pools={k:dict(rows=n,visits=n,epochs=1,second_pass_rows=0,quota=None) for k,n in inventory.items()},
        tail_policy='Final partial update is real rows only, same row coefficient; no replacement or tail renormalization',
        objective_identity='mean over S committed update objectives = sum_source w_source * mean_all_source_rows(row objective) at fixed model',
        coefficient_scope='Exact complete-pass accounting; individual updates may omit a source; not fixed realized loss/gradient share')


def shuffled_batches(inventory,batch,seed):
    if type(batch)!=int or batch<1:raise ValueError('positive effective batch required')
    order=[(k,i) for k,n in inventory.items() for i in range(n)]
    random.Random(seed).shuffle(order)
    for offset in range(0,len(order),batch):yield order[offset:offset+batch]
