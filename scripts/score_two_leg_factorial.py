"""CPU-only native greedy evaluation of independent first/second proof-edge interventions."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime
from itertools import product
import json
import os
from pathlib import Path
from statistics import fmean
import sys

from eval_binding_multihop import measure_chunk,sha,fraction

STATES=('unchanged','near','far','both')
REPS=('base','augmented')
CELLS=('forward','reverse')


def dump(p,obj):
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')


def must(ok,msg):
    if not ok:raise ValueError(msg)


def metrics(rows):
    return {'n':len(rows),'strict':sum(r['correct'] for r in rows),
            'format_and_stop':sum(r['format_ok'] and r['finish_reason'] in ('eos','newline') for r in rows),
            'actual_stop':dict(Counter(r['finish_reason'] for r in rows)),'conditional_CE':fmean(r['three_class_ce'] for r in rows),
            'full_vocab_first_CE':fmean(r['answer_token_ce'][0] for r in rows),'actual_prompt_seen':sum(bool(r['actual_exact_presentations']) for r in rows)}


def summarize(rows):
    scenes=defaultdict(dict)
    for r in rows:
        key=r['representation'],r['cell'],r['condition'];g=scenes[r['scene']]
        must(key not in g and r['correct']==(r['output_ids']==r['gold_ids'][:-2] and r['finish_reason'] in ('eos','newline')),'duplicate or wrong native score')
        g[key]=r
    groups=defaultdict(list)
    for scene,grid in scenes.items():
        must(set(grid)==set(product(REPS,CELLS,STATES)),'incomplete 16-cell scene')
        r=next(iter(grid.values()));tags=[r['subset'],r['subset']+'/'+r['layout'],r['subset']+'/'+r['cohort']]
        if r['anchor_widths_equal']:tags.append(r['subset']+'/equal-anchor-widths')
        if r['source_native_all12'] is not None:tags.append(r['subset']+'/original-all12-'+str(r['source_native_all12']).lower())
        for tag in set(tags):groups[tag].append(grid)
    report={}
    for tag,grids in groups.items():
        rs=[r for g in grids for r in g.values()]
        values=defaultdict(list)
        for g in grids:
            values['scene_all16'].append(all(r['correct'] for r in g.values()))
            for rep,cell in product(REPS,CELLS):
                q={state:g[rep,cell,state] for state in STATES}
                def hit(*keys):return all(q[key]['correct'] for key in keys)
                def output(k):return tuple(q[k]['output_ids']),q[k]['finish_reason']
                values['query_all4'].append(hit(*STATES))
                values['both_independent_single_flips_strict'].append(hit('unchanged','near','far'))
                values['both_independent_single_flips_change_raw'].append(all(output('unchanged')!=output(t) for t in ('near','far')))
                for a,b in (('unchanged','near'),('unchanged','far'),('unchanged','both'),('near','both'),('far','both')):
                    values[a+'_to_'+b+'_both_strict'].append(hit(a,b))
                    values[a+'_to_'+b+'_change_raw'].append(output(a)!=output(b))
        report[tag]={'scenes':len(grids),'all':metrics(rs),'conditions':{s:metrics([r for r in rs if r['condition']==s]) for s in STATES},
                     'by_gold':{a:metrics([r for r in rs if r['answer']==a]) for a in ('是','否','无法确定')},
                     'groups':{k:fraction(v) for k,v in values.items()}}
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--pack',type=Path,required=True);p.add_argument('--batch',type=int,default=16);a=p.parse_args()
    must(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and a.batch==16,'CPU-only fixed scoring settings required')
    base=a.pack;lock=json.loads((base/'inputs-freeze.json').read_bytes())
    delivery=json.loads((base/'delivery.json').read_bytes())
    for name,h in delivery.items():must(sha(base/name)==h,'changed delivered member '+name)
    sys.path.insert(0,str(base));import torch,torch_gpt as tg,torch_train as tt
    torch.set_num_threads(4);torch.set_num_interop_threads(1)
    must(not torch.cuda.is_available() and torch.get_num_threads()==4,'unexpected accelerator or thread count')
    must(sha(a.model)==lock['model_sha256'] and sha(base/'cases.jsonl')==lock['cases_sha256'],'changed checkpoint or cases')
    since=datetime.now().astimezone().isoformat(timespec='seconds');a.out.mkdir(exist_ok=False)
    dump(a.out/'inputs.json',{'deployment':False,'started_at':since,'model_sha256':lock['model_sha256'],'delivery_sha256':sha(base/'delivery.json'),
         'cases_sha256':lock['cases_sha256'],'device':'cpu','threads':4,'interop_threads':1,'batch':a.batch,'greedy_tokens':32,
         'CUDA_VISIBLE_DEVICES':os.environ['CUDA_VISIBLE_DEVICES'],'nice':os.getpriority(os.PRIO_PROCESS,0),'torch':str(torch.__version__)})
    print('started_at='+since+' cpu threads=4',flush=True)
    cfg,vocab,flat=tg.read_checkpoint(a.model);model=tg.GPT(cfg).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);persona=tt.PREFIX.format(**json.loads((base/'persona.json').read_bytes()))
    cases=[json.loads(b) for b in (base/'cases.jsonl').read_bytes().splitlines()]
    scores=[]
    with torch.inference_mode(),(a.out/'raw.jsonl').open('x',encoding='utf8',newline='\n') as f:
        for i in range(0,len(cases),a.batch):
            rows=cases[i:i+a.batch];prompts=[[tg.BOS]+enc.encode(persona+'问：'+r['question']+'\n答：') for r in rows]
            must(max(map(len,prompts))+32<=cfg['context'],'context truncation')
            ans=measure_chunk(torch,tg,model,enc,prompts,rows,32,'cpu')
            for r,src in zip(ans,rows,strict=True):
                r.update({k:v for k,v in src.items() if k not in r and k not in ('messages','world')})
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n');scores.append(r)
            f.flush()
            if len(scores)%160==0 or len(scores)==len(cases):print('rows='+str(len(scores)),flush=True)
    must(len(scores)==1920,'wrong row population')
    end=datetime.now().astimezone().isoformat(timespec='seconds')
    dump(a.out/'summary.json',{'started_at':since,'finished_at':end,'rows':len(scores),'raw_sha256':sha(a.out/'raw.jsonl'),'panels':summarize(scores)})
    print('finished_at='+end,flush=True)


if __name__=='__main__':main()
