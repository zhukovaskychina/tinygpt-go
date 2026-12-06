"""Explicit finite learning policies; no runtime task classification or solver."""
import hashlib
import math
import random

MODE='typed-finite-exposure-v1'
KINDS={'memory','language','rule','context'}


def make_plan(inventory,weights,policies,prior,batch,steps=None):
    keys=set(inventory)
    if not keys or any(set(x)!=keys for x in (weights,policies,prior)):
        raise ValueError('inventory, weights, explicit policies and prior keys must agree')
    if type(batch)!=int or batch<1:raise ValueError('positive integer effective batch required')
    if any(type(n)!=int or n<1 for n in inventory.values()):raise ValueError('positive row inventory required')
    if any(type(w) not in (int,float) or not math.isfinite(w) or w<=0 for w in weights.values()) or not math.isclose(sum(weights.values()),1,rel_tol=0,abs_tol=1e-12):
        raise ValueError('finite positive source weights must sum to one')
    eligible={};pools={};over_two=[]
    for key,n in inventory.items():
        policy=policies[key]
        if set(policy)!={'kind','passes','ceiling'} or policy['kind'] not in KINDS:
            raise ValueError('explicit learning kind/passes/ceiling required')
        passes=policy['passes'];limit=policy['ceiling']
        if type(passes)!=int or type(limit)!=int or not 1<=passes<=limit<=255:
            raise ValueError('positive bounded integer passes and uint8 ceiling required')
        if policy['kind'] in ('rule','context') and limit>2:
            raise ValueError('rules/context retain cumulative ceiling two')
        history=prior[key]
        if not isinstance(history,(bytes,bytearray)) or len(history)!=n or any(v>limit for v in history):
            raise ValueError('prior exposure bytes/shape exceed declared ceiling')
        indices=[i for i,v in enumerate(history) if v+passes<=limit]
        if not indices:raise ValueError('source has no eligible rows; cannot silently drop a capability')
        eligible[key]=indices
        active_maximum=max(history[i]+passes for i in indices)
        maximum=max(max(history),active_maximum)
        if active_maximum>2:over_two.append(key)
        pools[key]=dict(rows=n,eligible_rows=len(indices),excluded_at_cumulative_ceiling=n-len(indices),visits=len(indices)*passes,additional_passes=passes,kind=policy['kind'],cumulative_ceiling=limit,prior_min=min(history),prior_max=max(history),cumulative_max_after_phase=maximum,prior_sha256=hashlib.sha256(history).hexdigest())
    total=sum(x['visits'] for x in pools.values());count=(total+batch-1)//batch
    if steps is not None and (type(steps)!=int or steps!=count):raise ValueError('steps must exactly match finite scheduled visits')
    return dict(mode=MODE,schema='typed-finite-exposure-schedule-v1',batch=batch,steps=count,total_inventory_rows=sum(inventory.values()),total_visits=total,last_batch_rows=total-batch*(count-1),resume_supported=False,quotas=None,feasible_steps=[count,count],pool_weights=dict(weights),pools=pools,eligible_indices=eligible,row_coefficients={k:count*weights[k]/pools[k]['visits'] for k in inventory},execution_requires_amendment=over_two,formal_training_authorized=False,tail_policy='Real partial tail; no padding, replacement or tail renormalization',objective_identity='mean S update objectives = sum_source w * mean eligible unique row objectives at fixed parameters; repetition does not multiply source weight',coefficient_scope='Exact finite objective coefficients, not realized loss or gradient shares')


def shuffled_batches(plan,seed):
    order=[(key,i) for key,pool in plan['pools'].items() for _ in range(pool['additional_passes']) for i in plan['eligible_indices'][key]]
    random.Random(seed).shuffle(order)
    for start in range(0,len(order),plan['batch']):yield order[start:start+plan['batch']]


def require_execution_amendment(plan,amendment):
    required=set(plan['execution_requires_amendment'])
    scope=amendment.get('scope') if isinstance(amendment,dict) else None
    if required and (not isinstance(amendment,dict) or amendment.get('approved') is not True or not isinstance(amendment.get('user_instruction'),str) or not amendment['user_instruction'].strip() or not isinstance(scope,(list,tuple)) or any(not isinstance(k,str) for k in scope) or not required.issubset(set(scope))):
        raise ValueError('explicit scoped user contract amendment required before exceeding blanket two-visit limit')
