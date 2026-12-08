"""Read one S1024 model and score the registered paired 3–9 hop open prefixes."""
import argparse
from collections import Counter
from datetime import datetime
import gzip
import hashlib
from itertools import islice
import json
from pathlib import Path
import sys
import time

import depth_course_format as tail
import depth_direction_format as direction
from eval_binding_multihop import measure_chunk,sha
from eval_depth_course import Scores,addflag
from compare_depth_orientation_scores import OLD,DIR,compare

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'out/reasoning-expansion/clean-goal-20261201'
RELEASE=ROOT/'out/depth-course-direction-20261202-v1/release/extracted'
WEIGHT=BASE/'weights/mixed-2026-12-02-025654-anchored-role-repair-1024.json'
DATA=ROOT/'data/reasoning-diagnostics'
COHORTS=('familiar','public_novel')
SEMANTICS={'tail':(tail,DATA/'depth-course-3to9-v2',OLD),'direction':(direction,DATA/'depth-interior-direction-v1',DIR)}


def write(path,data):
    with path.open('x',encoding='utf8',newline='\n') as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--device',default='cpu');p.add_argument('--batch',type=int,default=8);p.add_argument('--threads',type=int,default=6)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(ROOT/'tools'));import torch,torch_gpt as tg,torch_train as tt
    if a.device=='cpu':torch.set_num_threads(a.threads);torch.set_num_interop_threads(1)
    model_hash=sha(WEIGHT);assert model_hash=='8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b'
    persona=RELEASE/'persona.json';assert sha(persona)=='8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888'
    code={p.name:sha(p) for p in [Path(__file__),ROOT/'scripts/eval_depth_course.py',ROOT/'scripts/eval_binding_multihop.py',ROOT/'scripts/prepare_open_rewire.py',Path(tg.__file__),Path(tt.__file__),persona,WEIGHT]}
    assert code['eval_binding_multihop.py']=='fd3e6ae0c4f518a05c2f75b4d2ca1b33935df533f91708ba742d3017855ad9de'
    keys=[];registered={}
    for depth in range(3,10):
        for label,(fmt,pack,release) in SEMANTICS.items():
            mf=pack/'manifest.json';assert sha(mf)==release
            info=json.loads(mf.read_bytes())['depths'][str(depth)]['open'];source=pack/info['file'];assert sha(source)==info['sha256']
            plans=list(islice(fmt.read_plans(source),8));assert len(plans)==8 and len({v['id'] for v in plans})==8
            assert all(plan['split']=='open' and plan['h']==depth and set(plan['names'])==set(COHORTS) for plan in plans)
            key=f'{label}-h{depth}';keys.append(key);rows_hash=hashlib.sha256();ids=set()
            for plan in plans:
                for cohort in COHORTS:
                    for row in fmt.rows(plan,cohort):
                        assert row['id'] not in ids;ids.add(row['id']);rows_hash.update(json.dumps([row['id'],row['question'],row['answer']],ensure_ascii=False,separators=(',',':')).encode()+b'\n')
            assert len(ids)==768
            registered[key]=dict(label=label,depth=depth,source=info,plans=plans,rendered_rows_sha256=rows_hash.hexdigest(),manifest=release,renderer=sha(Path(fmt.__file__)))
    start=datetime.now().astimezone().isoformat(timespec='seconds');write(a.out/'selection.json',{'started_at':start,'deployment':False,'settings':vars(a)|{'out':str(a.out)},'greedy_tokens':32,'code':code,'panels':registered})
    print('selected=10752 started_at='+start+' device='+a.device,flush=True)
    cfg,vocab,weights=tg.read_checkpoint(WEIGHT);net=tg.GPT(cfg).to(a.device).eval();net.load_flat(weights);del weights
    enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**json.loads(persona.read_bytes()));since=time.monotonic();count=0
    with torch.inference_mode():
        for key in keys:
            rec=registered[key];label=rec['label'];depth=rec['depth'];fmt=SEMANTICS[label][0];d=a.out/key;d.mkdir();raw=d/'raw.jsonl.gz';scores=Scores();rows_hash=hashlib.sha256()
            lock={**code,'manifest.json':rec['manifest'],rec['source']['file']:rec['source']['sha256'],'depth_course_format.py':rec['renderer']}
            write(d/'inputs.json',{'source':rec['source'],'opened':True,'split':'open','depth':depth,'cohorts':COHORTS,'limit':8,'device':a.device,'torch':str(torch.__version__),'batch_size':a.batch,'greedy_tokens':32,'sha256':lock})
            with gzip.open(raw,'xt',encoding='utf8',compresslevel=2) as out:
                for plan in rec['plans']:
                    both={}
                    for cohort in COHORTS:
                        rows=list(fmt.rows(plan,cohort));done=[]
                        for i in range(0,48,a.batch):
                            chunk=rows[i:i+a.batch];prompts=[[tg.BOS]+enc.encode(prefix+'问：'+r['question']+'\n答：') for r in chunk]
                            assert max(map(len,prompts))+32<=cfg['context']
                            for r in chunk:r.update(slot='label',view=r['arm'],style=r['profile'])
                            measured=measure_chunk(torch,tg,net,enc,prompts,chunk,32,a.device)
                            for r,m in zip(chunk,measured,strict=True):
                                assert m['correct']==(m['output_ids']==m['gold_ids'][:-2] and m['finish_reason'] in ('eos','newline'))
                                m.update({k:r[k] for k in ('scene','arm','world','cell','cohort')});out.write(json.dumps(m,ensure_ascii=False,allow_nan=False)+'\n')
                                rows_hash.update(json.dumps([m['id'],m['question'],m['answer']],ensure_ascii=False,separators=(',',':')).encode()+b'\n')
                            done.extend(measured);count+=len(measured)
                        both[cohort]=scores.update(plan,cohort,done);out.flush()
                    for k in both['familiar']:addflag(scores.joint['familiar+public_novel/'+k],both['familiar'][k] and both['public_novel'][k])
                    print(f'panel={key} scene={plan["id"]} rows={count}/10752 elapsed={time.monotonic()-since:.1f}s',flush=True)
            assert rows_hash.hexdigest()==rec['rendered_rows_sha256'];summary=scores.summary();summary['raw_sha256']=sha(raw);write(d/'summary.json',summary)
            if label=='direction':write(a.out/f'h{depth}-comparison.json',compare(a.out/f'tail-h{depth}',d))
    assert count==10752;end=datetime.now().astimezone().isoformat(timespec='seconds');write(a.out/'finished.json',{'deployment':False,'rows':count,'started_at':start,'finished_at':end,'selection_sha256':sha(a.out/'selection.json'),'comparison_sha256':{i:sha(a.out/f'h{i}-comparison.json') for i in range(3,10)}});print('finished_at='+end,flush=True)


if __name__=='__main__':main()
