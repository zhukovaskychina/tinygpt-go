"""Continue the registered S depth prefix on CPU, keeping verified completed GPU scenes."""
from collections import defaultdict
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

from score_s_depth_open_prefix import BASE,ROOT,RELEASE,WEIGHT,COHORTS,SEMANTICS,write
from compare_depth_orientation_scores import inspect,OLD,DIR
from eval_binding_multihop import measure_chunk,sha
from eval_depth_course import Scores,addflag

CPU=BASE/'s-depth-open-3to9-20261202-v1';PACK=BASE/'s-depth-open-gpu-packet-20261202-v1';OUT=BASE/'s-depth-open-cpu-after-gpu-20261202-v1'


def make_comparison(out,h):
    loaded=[inspect(out/f'{label}-h{h}',sign) for label,sign in (('tail',OLD),('direction',DIR))]
    both=[m for m,_ in loaded];assert all(p['depth']==h and p['split']=='open' and p['limit']==8 and p['greedy_tokens']==32 and p['sha256'][WEIGHT.name]==sha(WEIGHT) for p in both)
    return {'depth':h,'split':'open','scene_limit_per_cohort':8,'full_default_prefix':False,'common_cohorts':sorted(COHORTS),
        'old_tail_swap':loaded[0][1],'interior_direction':loaded[1][1],'raw_sha256':[sha(out/f'{label}-h{h}/raw.jsonl.gz') for label in ('tail','direction')],
        'per_panel_execution':{k:{field:p[field] for field in ('device','batch_size','cohort_devices')} for k,p in zip(('tail','direction'),both)}}


def main():
    selected=json.loads((CPU/'selection.json').read_bytes());assert sha(CPU/'selection.json')=='44afc304d493db87893f2cebce65501c158cf276b3202d3b8c5b8c2afcce969a'
    cache=defaultdict(list)
    source=PACK/'interrupted/complete-rows.jsonl'
    for line in source.read_bytes().splitlines():
        row=json.loads(line);cache[row['scene'],row['cohort']].append(row)
    assert len(cache)==6 and all(len(x)==48 for x in cache.values());OUT.mkdir(exist_ok=False)
    start=datetime.now().astimezone().isoformat(timespec='seconds');write(OUT/'resume.json',{'started_at':start,'device':'cpu','batch_size':8,'no_gpu':True,'reused_gpu_questions':288,'source_sha256':sha(source),'selection_sha256':sha(CPU/'selection.json')});print(f'started_at={start} reused_gpu_rows=288',flush=True)
    sys.path.insert(0,str(ROOT/'tools'));import torch,torch_gpt as tg,torch_train as tt
    torch.set_num_threads(6);torch.set_num_interop_threads(1);persona=RELEASE/'persona.json';code=selected['code'];assert sha(WEIGHT)==code[WEIGHT.name] and sha(persona)==code['persona.json']
    cfg,vocab,flat=tg.read_checkpoint(WEIGHT);net=tg.GPT(cfg).eval();net.load_flat(flat);del flat;enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**json.loads(persona.read_bytes()));since=time.monotonic();count=0;new=0
    with torch.inference_mode():
        for depth in range(5,10):
            for label,(fmt,pack,manifest) in SEMANTICS.items():
                key=f'{label}-h{depth}';rec=selected['panels'][key];d=OUT/key;d.mkdir();chunks=d/'chunks';chunks.mkdir();scores=Scores();membership=hashlib.sha256();devices={};raw=d/'raw.jsonl.gz'
                assert sha(pack/'manifest.json')==manifest==rec['manifest'] and sha(pack/rec['source']['file'])==rec['source']['sha256'] and sha(Path(fmt.__file__))==rec['renderer']
                with gzip.open(raw,'xt',encoding='utf8',compresslevel=2) as f:
                    for plan in rec['plans']:
                        flags={}
                        for cohort in COHORTS:
                            batch=list(fmt.rows(plan,cohort));done=[];prior=cache.get((plan['id'],cohort)) if key=='tail-h5' else None
                            if prior is not None:done=prior;device='cuda'
                            else:
                                device='cpu'
                                for i in range(0,48,8):
                                    chunk=batch[i:i+8];prompts=[[tg.BOS]+enc.encode(prefix+'问：'+r['question']+'\n答：') for r in chunk];assert max(map(len,prompts))+32<=cfg['context']
                                    for r in chunk:r.update(slot='label',view=r['arm'],style=r['profile'])
                                    result=measure_chunk(torch,tg,net,enc,prompts,chunk,32,'cpu')
                                    for r,m in zip(chunk,result,strict=True):m.update({k:r[k] for k in ('scene','cohort','arm','world','cell')})
                                    done.extend(result)
                                new+=48
                            assert len(done)==48;devices[plan['id']+'/'+cohort]=device;flags[cohort]=scores.update(plan,cohort,done)
                            q=chunks/(plan['id']+'-'+cohort+'.jsonl.gz');tmp=q.with_suffix('.partial')
                            with gzip.open(tmp,'xt',encoding='utf8',compresslevel=2) as cf:
                                for row,exp in zip(done,batch,strict=True):
                                    assert all(row[k]==exp[k] for k in ('id','question','answer','arm','world','cell','cohort')) and row['correct']==(row['gold_ids'][:-2]==row['output_ids'] and row['finish_reason'] in ('eos','newline'))
                                    membership.update(json.dumps([row['id'],row['question'],row['answer']],ensure_ascii=False,separators=(',',':')).encode()+b'\n')
                                    row={**row,'execution_device':device,'execution_batch_size':4 if device=='cuda' else 8};line=json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n';cf.write(line);f.write(line)
                            tmp.rename(q);count+=48;f.flush()
                        for flag in flags['familiar']:addflag(scores.joint['familiar+public_novel/'+flag],flags['familiar'][flag] and flags['public_novel'][flag])
                        print(f'panel={key} scene={plan["id"]} accumulated={count} cpu_scored={new} elapsed={time.monotonic()-since:.1f}s',flush=True)
                assert membership.hexdigest()==rec['rendered_rows_sha256'];mode='mixed' if len(set(devices.values()))>1 else 'cpu';lock={**code,'manifest.json':manifest,rec['source']['file']:rec['source']['sha256'],'depth_course_format.py':rec['renderer'],Path(__file__).name:sha(Path(__file__))}
                write(d/'inputs.json',{'source':rec['source'],'opened':True,'split':'open','depth':depth,'cohorts':COHORTS,'limit':8,'device':mode,'torch':str(torch.__version__),'batch_size':{'cpu':8,'cuda':4} if mode=='mixed' else 8,'greedy_tokens':32,'cohort_devices':devices,'sha256':lock})
                result=scores.summary();result['raw_sha256']=sha(raw);write(d/'summary.json',result)
            write(OUT/f'h{depth}-comparison.json',make_comparison(OUT,depth))
    assert count==7680 and new==7392;end=datetime.now().astimezone().isoformat(timespec='seconds');write(OUT/'finished.json',{'finished_at':end,'started_at':start,'rows':count,'cpu_new':new,'gpu_reused':288});print('finished_at='+end,flush=True)


if __name__=='__main__':main()
