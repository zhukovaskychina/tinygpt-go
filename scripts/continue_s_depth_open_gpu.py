"""Resume unmeasured complete depth panels under a memory and GPU duty-cycle bound."""
import argparse
from collections import Counter
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

import depth_course_format as tail
import depth_direction_format as direction
from eval_depth_course import Scores,addflag
from eval_binding_multihop import measure_chunk,sha
from compare_depth_orientation_scores import compare

COHORTS=('familiar','public_novel')


def write(p,value):
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('selection','calibration','persona','model','tools','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--selection-sha',required=True);p.add_argument('--calibration-sha',required=True);p.add_argument('--first-depth',type=int,default=4)
    p.add_argument('--batch',type=int,default=4);p.add_argument('--duty',type=float,default=.2);p.add_argument('--min-free-gib',type=int,default=6)
    a=p.parse_args();assert sha(a.selection)==a.selection_sha and sha(a.calibration)==a.calibration_sha and 3<=a.first_depth<=9 and 0<a.duty<=.2
    selected=json.loads(a.selection.read_bytes());code=selected['code'];assert sha(a.model)=='8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b'
    assert sha(a.persona)==code['persona.json'];local=Path(__file__).resolve().parent
    sys.path.insert(0,str(a.tools));import torch,torch_gpt as tg,torch_train as tt
    for name in ('eval_depth_course.py','eval_binding_multihop.py','prepare_open_rewire.py'):assert sha(local/name)==code[name]
    assert sha(Path(tg.__file__))==code['torch_gpt.py'] and sha(Path(tt.__file__))==code['torch_train.py']
    torch.set_num_threads(1);torch.cuda.set_per_process_memory_fraction(.045)
    def space():
        polls=0
        while torch.cuda.mem_get_info()[0]<a.min_free_gib*1024**3:
            if polls%6==0:print('yielding_to_training_at='+datetime.now().astimezone().isoformat(timespec='seconds'),flush=True)
            polls+=1;time.sleep(5)
    space();cfg,vocab,flat=tg.read_checkpoint(a.model);net=tg.GPT(cfg).to('cuda').eval();net.load_flat(flat);del flat
    enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**json.loads(a.persona.read_bytes()));a.out.mkdir(parents=True,exist_ok=False)
    start=datetime.now().astimezone().isoformat(timespec='seconds');print(f'started_at={start} batch={a.batch} selected={a.selection_sha}',flush=True)
    def score(fmt,plan,cohort):
        rows=list(fmt.rows(plan,cohort));done=[]
        for i in range(0,48,a.batch):
            chunk=rows[i:i+a.batch];prompts=[[tg.BOS]+enc.encode(prefix+'问：'+r['question']+'\n答：') for r in chunk]
            assert max(map(len,prompts))+32<=cfg['context'] and all(enc.decode(ids[1:])==prefix+'问：'+r['question']+'\n答：' for ids,r in zip(prompts,chunk))
            for r in chunk:r.update(slot='label',view=r['arm'],style=r['profile'])
            space();before=time.monotonic();result=measure_chunk(torch,tg,net,enc,prompts,chunk,32,'cuda');torch.cuda.synchronize()
            torch.cuda.empty_cache();wait=(time.monotonic()-before)*(1/a.duty-1)
            for m,r in zip(result,chunk,strict=True):
                assert m['correct']==(m['output_ids']==m['gold_ids'][:-2] and m['finish_reason'] in ('eos','newline'))
                m.update({k:r[k] for k in ('scene','arm','world','cell','cohort')})
            done.extend(result);time.sleep(wait)
        return done
    with torch.inference_mode():
        reference=[json.loads(s) for s in a.calibration.read_bytes().splitlines()];plan=selected['panels']['tail-h3']['plans'][0]
        calibration=[r for c in COHORTS for r in score(tail,plan,c)];assert len(reference)==len(calibration)==96
        mismatch=[];ce_diff=0;full_diff=0
        for x,y in zip(reference,calibration,strict=True):
            assert x['id']==y['id'] and x['gold_ids']==y['gold_ids'] and x['question']==y['question']
            if any(x[k]!=y[k] for k in ('raw','output_ids','correct','finish_reason')):mismatch.append(x['id'])
            ce_diff=max(ce_diff,abs(x['three_class_ce']-y['three_class_ce']));full_diff=max(full_diff,max(abs(u-v) for u,v in zip(x['gold_token_ce'],y['gold_token_ce'],strict=True)))
        with (a.out/'gpu-calibration.jsonl').open('x',encoding='utf8',newline='\n') as f:
            for row in calibration:f.write(json.dumps(row,ensure_ascii=False)+'\n')
        compare_result={'rows':96,'scene':plan['id'],'cpu_raw_sha256':a.calibration_sha,'gpu_raw_sha256':sha(a.out/'gpu-calibration.jsonl'),'greedy_mismatches':mismatch,'max_conditional_ce_abs_delta':ce_diff,'max_gold_token_ce_abs_delta':full_diff,'pass':not mismatch and ce_diff<=.001 and full_diff<=.002}
        write(a.out/'calibration.json',compare_result);assert compare_result['pass'],compare_result;print('calibration_passed='+str(compare_result),flush=True)
        since=time.monotonic();count=0
        for depth in range(a.first_depth,10):
            for label,fmt in (('tail',tail),('direction',direction)):
                key=f'{label}-h{depth}';rec=selected['panels'][key];assert sha(Path(fmt.__file__))==rec['renderer'];folder=a.out/key;folder.mkdir();raw=folder/'raw.jsonl.gz';scores=Scores();ids=hashlib.sha256()
                inputs={**code,'manifest.json':rec['manifest'],rec['source']['file']:rec['source']['sha256'],'depth_course_format.py':rec['renderer'],Path(__file__).name:sha(Path(__file__))}
                write(folder/'inputs.json',{'source':rec['source'],'opened':True,'split':'open','depth':depth,'cohorts':COHORTS,'limit':8,'device':'cuda','torch':str(torch.__version__),'batch_size':a.batch,'greedy_tokens':32,'sha256':inputs,'selection_sha256':a.selection_sha})
                with gzip.open(raw,'xt',encoding='utf8',compresslevel=2) as f:
                    for plan in rec['plans']:
                        both={}
                        for cohort in COHORTS:
                            measured=score(fmt,plan,cohort);both[cohort]=scores.update(plan,cohort,measured);count+=48
                            for m in measured:
                                ids.update(json.dumps([m['id'],m['question'],m['answer']],ensure_ascii=False,separators=(',',':')).encode()+b'\n');f.write(json.dumps(m,ensure_ascii=False,allow_nan=False)+'\n')
                            f.flush()
                        for flag in both['familiar']:addflag(scores.joint['familiar+public_novel/'+flag],both['familiar'][flag] and both['public_novel'][flag]);
                        print(f'panel={key} scene={plan["id"]} rows={count} elapsed={time.monotonic()-since:.1f}s',flush=True)
                assert ids.hexdigest()==rec['rendered_rows_sha256'];res=scores.summary();res['raw_sha256']=sha(raw);write(folder/'summary.json',res)
            write(a.out/f'h{depth}-comparison.json',compare(a.out/f'tail-h{depth}',a.out/f'direction-h{depth}'))
    assert count==(10-a.first_depth)*1536;end=datetime.now().astimezone().isoformat(timespec='seconds');write(a.out/'finished.json',{'started_at':start,'finished_at':end,'count':count,'deployment':False,'selection_sha256':a.selection_sha,'calibration_sha256':sha(a.out/'calibration.json'),'peak_cuda_allocator_bytes':torch.cuda.max_memory_reserved(),'duty':a.duty,'minimum_free_gib':a.min_free_gib,'batch':a.batch});print('finished_at='+end,flush=True)


if __name__=='__main__':main()
