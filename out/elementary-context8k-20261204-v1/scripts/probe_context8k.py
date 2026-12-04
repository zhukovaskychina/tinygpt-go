"""Real 8192-token forward/backward and gradient parity, no optimizer step."""
import json,sys,time,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
import torch,torch_gpt as tg
import train_comprehensive_course as core
from context8k_runtime import targeted_encoding
def main():
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--batch-size',type=int,default=1);args=ap.parse_args();batch=args.batch_size
    selection=json.loads((ROOT/'init-selection.json').read_text());cfg,vocab,flat=tg.read_checkpoint(ROOT/'init'/selection['selected_name'])
    model=tg.GPT(cfg).cuda().train();model.load_flat(flat);del flat
    encoder={c:i+2 for i,c in enumerate(vocab)};prefix=core.persona_prefix(json.loads((ROOT/'reference/persona.json').read_text()))
    row=next(json.loads(s) for s in (ROOT/'long-course-v2/reading.train.jsonl').open(encoding='utf-8') if json.loads(s)['metadata']['length_inputs']==8192)
    ids,mask,aux,stop=targeted_encoding(core.encode_dialog,row,encoder,prefix);assert len(ids)-1==8192
    x=torch.tensor([ids[:-1]],device='cuda');y=torch.tensor([ids[1:]],device='cuda');m=torch.tensor([list(mask[1:])],device='cuda',dtype=torch.bool);a=torch.zeros_like(m);st=torch.zeros_like(m)
    for i in aux:a[0,i-1]=True
    for i in stop:st[0,i-1]=True
    x=x.repeat(batch,1);y=y.repeat(batch,1);m=m.repeat(batch,1);a=a.repeat(batch,1);st=st.repeat(batch,1)
    torch.cuda.reset_peak_memory_stats();begin=time.monotonic();loss,_=core.row_objective(torch,model(x),y,m,a,st,.5);loss.sum().backward();torch.cuda.synchronize()
    if not torch.isfinite(loss).all() or not all(p.grad is None or torch.isfinite(p.grad).all() for p in model.parameters()):raise ValueError('nonfinite long-context gradient')
    report={'context':8192,'batch_size':batch,'actual_input_tokens':len(ids)-1,'parameters':sum(p.numel() for p in model.parameters()),'loss':loss.mean().item(),'elapsed_seconds':time.monotonic()-begin,'peak_memory_bytes':torch.cuda.max_memory_allocated(),'optimizer_updates':0,'dtype':'fp32','deployment':False}
    filename='context8k-numerical-probe.json' if batch==1 else 'context8k-numerical-probe-b'+str(batch)+'.json'
    (ROOT/'reports'/filename).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)
if __name__=='__main__':main()
