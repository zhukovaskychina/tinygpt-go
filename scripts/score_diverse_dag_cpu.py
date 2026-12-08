"""Native CPU greedy and answer CE on the family-isolated sparse DAGs, by weak skeleton and unknown mechanism."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime
from itertools import product
import json
import os
from pathlib import Path
from statistics import fmean
import sys

from eval_binding_multihop import measure_chunk,fraction,sha

REPS=('base','augmented');WORLDS=('positive','negative','unknown');CELLS=('forward','reverse')


def must(ok,why):
    if not ok:raise ValueError(why)


def dump(p,value):
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(value,f,ensure_ascii=False,allow_nan=False,indent=2);f.write('\n')


def summarize(rows):
    scenes=defaultdict(dict);strata=defaultdict(list)
    for r in rows:
        k=r['representation'],r['world'],r['cell'];group=scenes[r['scene']]
        must(k not in group and r['correct']==(r['output_ids']==r['gold_ids'][:-2] and r['finish_reason'] in ('eos','newline')),'wrong strict decision/duplicate')
        group[k]=r
    for scene,g in scenes.items():
        must(set(g)==set(product(REPS,WORLDS,CELLS)),'incomplete semantic scene')
        row=next(iter(g.values()))
        for s in ('all','unknown/'+row['layout'],'family/'+str(row['family']),'width/'+str(row['width'])):strata[s].append(g)
    def token_metrics(rs):
        return {'n':len(rs),'strict_exact':sum(r['correct'] for r in rs),'format_and_stop':sum(r['format_ok'] and r['finish_reason'] in ('eos','newline') for r in rs),
                'actual_stop':dict(Counter(r['finish_reason'] for r in rs)),'conditional_CE':fmean(r['three_class_ce'] for r in rs),
                'full_vocab_first_CE':fmean(r['answer_token_ce'][0] for r in rs),'predictions':dict(Counter(r['terminal_answer'] or '<other>' for r in rs))}
    result={}
    for key,groups in strata.items():
        whole=[];tri=[];cl=[];same=[]
        rs=[r for g in groups for r in g.values()]
        for g in groups:
            whole.append(all(r['correct'] for r in g.values()))
            for rep,cell in product(REPS,CELLS):
                u=[g[rep,w,cell] for w in WORLDS];tri.append(all(r['correct'] for r in u))
                same.append(len({(tuple(r['output_ids']),r['finish_reason']) for r in u})==1)
                cl.append(u[0]['correct'] and u[1]['correct'])
        result[key]={'scenes':len(groups),'all12':fraction(whole),'same_query_all3':fraction(tri),'positive_and_negative_both':fraction(cl),
                     'three_worlds_identical_tokens_and_stop':fraction(same),'scores':token_metrics(rs),
                     'by_gold':{a:token_metrics([r for r in rs if r['answer']==a]) for a in ('是','否','无法确定')},
                     'family_keys':sorted({r['weak_family'] for r in rs})}
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,required=True);p.add_argument('--expected-model-sha',required=True)
    p.add_argument('--pack',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--split',default='dev',choices=('dev','train'))
    p.add_argument('--threads',type=int,default=4);args=p.parse_args()
    must(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 1<=args.threads<=4,'native CPU only')
    base=args.pack;lock=json.loads((base/'manifest.json').read_bytes());delivery=json.loads((base/'delivery.json').read_bytes())
    for name,h in delivery.items():must(sha(base/name)==h,'changed delivery '+name)
    source=base/(args.split+'.jsonl');registry=base/'families.json'
    must(sha(source)==lock['files'][source.name] and sha(registry)==lock['files'][registry.name] and sha(args.model)==args.expected_model_sha,'data/model input changed')
    family={r['scene']:r for r in json.loads(registry.read_bytes()) if r['split']==args.split}
    cases=[json.loads(b) for b in source.read_bytes().splitlines()]
    must(len(cases)==len(family)*12 and len({r['id'] for r in cases})==len(cases) and set(family)=={r['scene'] for r in cases},'population mismatch')
    sys.path.insert(0,str(base));import torch,torch_gpt as tg,torch_train as tt
    torch.set_num_threads(args.threads);torch.set_num_interop_threads(1);must(not torch.cuda.is_available(),'accelerator visible')
    since=datetime.now().astimezone().isoformat(timespec='seconds');args.out.mkdir(exist_ok=False)
    dump(args.out/'inputs.json',{'model_sha256':args.expected_model_sha,'source_sha256':sha(source),'manifest_sha256':sha(base/'manifest.json'),
        'delivery_sha256':sha(base/'delivery.json'),'device':'cpu','threads':args.threads,'interop_threads':1,'batch':12,'greedy_tokens':32,
        'torch':str(torch.__version__),'nice':os.getpriority(os.PRIO_PROCESS,0),'CUDA_VISIBLE_DEVICES':'','deployment':False,'split':args.split,'started_at':since})
    print('started_at='+since+' model='+args.expected_model_sha,flush=True)
    cfg,vocab,flat=tg.read_checkpoint(args.model);model=tg.GPT(cfg).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);persona=tt.PREFIX.format(**json.loads((base/'persona.json').read_bytes()));scored=[]
    with torch.inference_mode(),(args.out/'raw.jsonl').open('x',encoding='utf8',newline='\n') as f:
        for i in range(0,len(cases),12):
            block=cases[i:i+12];prompts=[[tg.BOS]+enc.encode(persona+'问：'+r['question']+'\n答：') for r in block]
            must(max(map(len,prompts))+32<=cfg['context'],'context truncated')
            for r,src in zip(measure_chunk(torch,tg,model,enc,prompts,block,32,'cpu'),block,strict=True):
                r.update({k:src[k] for k in ('scene','representation','world','cell','width','layout')})
                r.update(family=family[src['scene']]['family'],weak_family=family[src['scene']]['weak_unrooted_family'])
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n');scored.append(r)
            f.flush()
            if len(scored)%120==0 or len(scored)==len(cases):print('rows='+str(len(scored)),flush=True)
    end=datetime.now().astimezone().isoformat(timespec='seconds')
    dump(args.out/'summary.json',{'started_at':since,'finished_at':end,'raw_sha256':sha(args.out/'raw.jsonl'),'panels':summarize(scored)})
    print('finished_at='+end,flush=True)


if __name__=='__main__':main()
