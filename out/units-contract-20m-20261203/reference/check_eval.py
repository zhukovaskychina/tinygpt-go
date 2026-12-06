import sys,importlib.util,torch,json
from pathlib import Path
root=Path('/root/autodl-tmp/units-contract-20m-20261203')
ref=root/'out/units-contract-20m-20261203/reference'
sys.path.insert(0,str(ref))
import torch_gpt as tg
spec=importlib.util.spec_from_file_location('evaluation',root/'scripts/eval_units_contract.py')
e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
torch.set_num_threads(4);torch.manual_seed(42)
cfg={'dim':16,'layers':2,'heads':2,'context':256,'vocab_size':32,'gelu':True}
m=tg.GPT(cfg).cuda().eval(); enc=tg.Encoder('abcdefghijklmnopqrstuvwxyz\n。甲乙')
ps=[[0]+enc.encode(s) for s in ('abc','abcd','abcdefg','zyx')]
with torch.inference_mode(): reference=tg.generate_batch(m,enc,ps,24,{enc.ids['\n']},'cuda',4)
actual=e.generate_with_stops(torch,tg,m,enc,ps,24,'cuda',4)
assert [enc.decode(seq[len(p):]) for seq,p in zip(reference,ps)]==[v['text'] for v in actual]
print(json.dumps({'generation_reference_match':True,'rows':len(ps),'device':'cuda','dtype':'fp32','stops':[x['stop'] for x in actual]}))
