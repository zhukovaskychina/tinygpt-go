"""Read-only model parity and scoped snapshot tests; no student updates."""
import importlib.util,json,sys,unittest
from pathlib import Path
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
public=module('public_model',ROOT/'tools/torch_gpt.py')
reference=module('evaluation_model',ROOT/'reference/eval-tools/torch_gpt.py')
selection=json.loads((ROOT/'init-selection.json').read_text())
path=ROOT/'init'/selection['selected_name']
cfg,vocab,flat=public.read_checkpoint(path)
a=public.GPT(cfg).cuda().eval();a.load_flat(flat)
b=reference.GPT(cfg).cuda().eval();b.load_flat(flat)
del flat
cases=[[0,15,23,41,50],[0,25,55],[0,100,101,102,104,107,111]]
report={'device':'cuda','dtype':'fp32','cases':[],'student_updates':0}
with torch.no_grad():
    for ids in cases:
        t=torch.tensor([ids],device='cuda');x=a(t);y=b(t)
        delta=(x-y).abs().max().item()
        if not torch.isfinite(y).all() or delta>1e-5:raise ValueError('unpadded evaluator parity failed')
        report['cases'].append({'length':len(ids),'public_reference_max_abs_error':delta})
    width=max(map(len,cases));ids=torch.zeros((len(cases),width),dtype=torch.long,device='cuda')
    positions=torch.zeros_like(ids);mask=torch.zeros_like(ids,dtype=torch.bool)
    for i,seq in enumerate(cases):
        n=len(seq);ids[i,-n:]=torch.tensor(seq,device='cuda');positions[i,-n:]=torch.arange(n,device='cuda');mask[i,-n:]=True
    padded=b(ids,positions=positions,pad_mask=mask)
    for i,seq in enumerate(cases):
        single=a(torch.tensor([seq],device='cuda'))
        delta=(padded[i,-len(seq):]-single[0]).abs().max().item()
        if not torch.isfinite(padded[i,-len(seq):]).all() or delta>2e-4:raise ValueError('padded evaluation parity failed: '+str(delta))
        report['cases'][i]['padded_vs_single_max_abs_error']=delta
(ROOT/'reports').mkdir(parents=True,exist_ok=True)
(ROOT/'reports/evaluator-parity.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report),flush=True)
del a,b;torch.cuda.empty_cache()
suite=unittest.TestLoader().loadTestsFromName('test_source_components')
result=unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful() or result.skipped:raise SystemExit(1)
