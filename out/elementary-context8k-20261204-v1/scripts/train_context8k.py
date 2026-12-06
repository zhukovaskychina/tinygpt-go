"""Explicit 8K source components with inherited cumulative exposure limits."""
import hashlib,json,math,sys
from pathlib import Path
import train_comprehensive_course as core
from context8k_runtime import ExposureQueue,targeted_encoding
def configure(manifest):
    if manifest.get('curriculum_layout')!='source-components-context8k-v1':raise ValueError('8K layout required')
    weights=manifest['component_weights'];pools=manifest['pools']
    if set(weights)!=set(pools) or any(not math.isfinite(w) or w<=0 for w in weights.values()) or not math.isclose(sum(weights.values()),1,abs_tol=1e-12):raise ValueError('invalid fixed component weights')
    old={k:v for k,v in weights.items() if k.endswith('.old')}
    if set(old)!={c+'.old' for c in ('math','reasoning','dialogue','essay','tools','cot')} or any(not math.isclose(v,.4/6,abs_tol=1e-12) for v in old.values()):raise ValueError('six old capability components must retain 40 percent')
    if not math.isclose(weights['knowledge.new'],.12):raise ValueError('knowledge objective must retain 12 percent')
    for k,v in pools.items():
        if v['capability']!=k.split('.')[0] or v['replay_class']!=k.rsplit('.',1)[-1]:raise ValueError('declared component/source identity mismatch')
    core.BASE_QUOTAS={k:1 for k in weights};core.POOL_WEIGHTS=dict(weights)
def main():
    argv=sys.argv[1:];path=Path(argv[argv.index('--manifest')+1]);m=json.loads(path.read_text(encoding='utf-8'));configure(m)
    seed=int(argv[argv.index('--seed')+1]);steps=int(argv[argv.index('--steps')+1]);plan=core.budget_plan({k:v['rows'] for k,v in m['pools'].items()},None,steps,core.POOL_MEAN_MODE)
    prior={};projection={}
    for j,k in enumerate(core.BASE_QUOTAS):
        n=m['pools'][k]['rows'];desc=m.get('prior_exposures',{}).get(k)
        data=(path.parent/desc['path']).read_bytes() if desc else bytes(n)
        if desc and hashlib.sha256(data).hexdigest()!=desc['sha256']:raise ValueError('prior exposure SHA changed')
        q=ExposureQueue(n,plan['pools'][k]['visits'],seed+j,data);counts=list(data)
        for i in q.order:counts[i]+=1
        if min(counts)<1 or max(counts)>2:raise ValueError('incomplete coverage or cumulative overexposure')
        prior[seed+j]=(n,data);projection[k]={'rows':n,'prior_visits':sum(data),'new_visits':len(q.order),'cumulative_min':min(counts),'cumulative_max':max(counts)}
    base=core.encode_dialog;core.encode_dialog=lambda row,encoder,prefix:targeted_encoding(base,row,encoder,prefix)
    def factory(n,visits,s):
        expected,data=prior[s]
        if n!=expected:raise ValueError('source inventory differs from prior exposure mapping')
        return ExposureQueue(n,visits,s,data)
    core.FiniteQueue=factory
    original_report=core.exposure_report
    def exposure_report(corpora,queues,out,*args,**kwargs):
        result=original_report(corpora,queues,out,*args,**kwargs);summary={}
        for k,q in queues.items():
            total=bytes(a+b for a,b in zip(q.prior_exposure,q.exposure))
            if max(total,default=0)>2:raise ValueError('committed cumulative exposure exceeded two')
            (out/(k+'.cumulative-exposure.u8')).write_bytes(total);summary[k]={'min':min(total,default=0),'max':max(total,default=0),'visits':sum(total),'sha256':hashlib.sha256(total).hexdigest()}
        core.save_json(out/'cumulative-exposure.json',summary);return result
    core.exposure_report=exposure_report
    output=Path(argv[argv.index('--out')+1]);core.save_json(Path(str(output)+'.coverage-preflight.json'),projection)
    if '--verify-only' in argv:raise ValueError('run unit tests in a separate fresh process')
    core.main()
if __name__=='__main__':main()
