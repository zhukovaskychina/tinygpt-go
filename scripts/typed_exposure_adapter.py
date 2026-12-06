"""Install a typed finite schedule on a new private repaired-trainer snapshot."""
import contextlib
import hashlib
import json
import sys
from pathlib import Path
from typed_exposure_schedule import MODE,make_plan,shuffled_batches,require_execution_amendment


@contextlib.contextmanager
def install(core,inventory,weights,policies,prior,batch):
    plan=make_plan(inventory,weights,policies,prior,batch)
    names=('COMPLETE_PASS_MODE','BASE_QUOTAS','POOL_WEIGHTS','budget_plan','shuffled_batches','FiniteQueue','exposure_report')
    old={name:getattr(core,name) for name in names}
    def budget(actual,b,steps=None,mode=MODE):
        if actual!=inventory or b!=batch or mode!=MODE:raise ValueError('typed manifest/actual inventory, batch or mode differs')
        if steps is not None and steps!=plan['steps']:raise ValueError('steps differ from finite typed schedule')
        return plan
    def batches(actual,b,seed):
        budget(actual,b)
        yield from shuffled_batches(plan,seed)
    class Queue:
        def __init__(self,n,visits,seed):self.exposure=bytearray(n)
    def report(corpora,queues,out,*args,**kwargs):
        result=old['exposure_report'](corpora,queues,out,*args,**kwargs);cumulative={}
        for key,q in queues.items():
            values=bytes(a+b for a,b in zip(prior[key],q.exposure))
            if len(values)!=inventory[key] or max(values)>policies[key]['ceiling']:raise ValueError('actual committed exposure exceeded typed policy')
            if any(q.exposure[i]>policies[key]['passes'] or q.exposure[i] and i not in eligible[key] for i in range(len(values))):raise ValueError('unplanned committed row exposure')
            path=out/(key+'.cumulative-exposure.u8');path.write_bytes(values)
            cumulative[key]=dict(min=min(values),max=max(values),visits=sum(values),sha256=hashlib.sha256(values).hexdigest(),policy=policies[key])
            result[key]['row_cumulative_coefficient']='actual committed exposure times fixed coefficient; typed finite repetitions'
        core.save_json(out/'cumulative-exposure.json',cumulative);core.save_json(out/'exposure.json',result)
        return result
    eligible={k:set(v) for k,v in plan['eligible_indices'].items()}
    core.COMPLETE_PASS_MODE=MODE;core.BASE_QUOTAS={k:1 for k in inventory};core.POOL_WEIGHTS=dict(weights)
    core.budget_plan=budget;core.shuffled_batches=batches;core.FiniteQueue=Queue;core.exposure_report=report
    try:yield plan
    finally:
        for name,value in old.items():setattr(core,name,value)


def main():
    import train_comprehensive_course as core
    if not hasattr(core,'COMPLETE_PASS_MODE'):
        raise ValueError('Run this adapter inside a frozen repaired-core snapshot; the historical repository core is incompatible')
    from train_repaired_course import configure
    argv=sys.argv[1:];path=Path(argv[argv.index('--manifest')+1]);manifest=json.loads(path.read_text(encoding='utf8'))
    if manifest.get('training_mode')!=MODE:raise ValueError('typed training manifest required')
    init=Path(argv[argv.index('--init')+1]);required=manifest['required_init']
    with init.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    if str(init)!=required['path'] or digest!=required['sha256']:raise ValueError('typed phase initialization identity differs')
    configure(manifest)
    inventory={k:v['rows'] for k,v in manifest['pools'].items()};prior={}
    for key,n in inventory.items():
        desc=manifest['prior_exposures'][key];data=Path(desc['path']).read_bytes()
        if hashlib.sha256(data).hexdigest()!=desc['sha256'] or len(data)!=n:raise ValueError('prior exposure SHA/shape differs')
        prior[key]=data
    batch=int(argv[argv.index('--batch')+1]);policies=manifest['exposure_policies']
    with install(core,inventory,manifest['component_weights'],policies,prior,batch) as plan:
        if '--plan-only' not in argv:require_execution_amendment(plan,manifest.get('exposure_contract_amendment'))
        # Existing true-target-only history guard and reserved-name checks remain active.
        from context8k_runtime import targeted_encoding
        original=core.encode_dialog
        def encode(row,encoder,prefix):
            names=[name for names in manifest.get('evaluation_names',{}).values() for name in names]
            if any(name in message['content'] for name in names for message in row['messages']):raise ValueError('reserved evaluation entity in training text')
            return targeted_encoding(original,row,encoder,prefix)
        core.encode_dialog=encode
        try:core.main()
        finally:core.encode_dialog=original


if __name__=='__main__':main()
