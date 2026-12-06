"""Private GPU teacher batch inference with complete raw outputs/provenance."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import signal
import time
import traceback


def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(value):return hashlib.sha256(value.encode('utf-8')).hexdigest()
def hashes(job):return digest(canonical({'system':job['system'],'prompt':job['prompt']})),digest(canonical(job))
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def parse_args():
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,required=True);p.add_argument('--jobs',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--batch',type=int,default=24);p.add_argument('--limit',type=int)
    p.add_argument('--seed',type=int,default=20261203);p.add_argument('--resume',action='store_true');return p.parse_args()


def main():
    args=parse_args();started=now();start=time.monotonic();print('teacher_started_at='+started,flush=True)
    jobs=[json.loads(line) for line in args.jobs.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if args.limit:jobs=jobs[:args.limit]
    if len({j['id'] for j in jobs})!=len(jobs):raise ValueError('duplicate job IDs')
    expected={j['id']:hashes(j) for j in jobs};seen=set()
    if args.out.exists():
        if not args.resume:raise FileExistsError(args.out)
        for line in args.out.read_text(encoding='utf-8').splitlines():
            r=json.loads(line);identifier=r['job_id']
            if identifier in seen or identifier not in expected or (r['input_sha256'],r['job_sha256'])!=expected[identifier]:raise ValueError('resume output/input mismatch')
            seen.add(identifier)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    meta_path=args.out.with_suffix(args.out.suffix+'.meta.json')
    if meta_path.exists() and not (args.resume and args.out.exists()):
        raise FileExistsError('preserve previous run metadata; choose a new output path')
    model_manifest=args.model.parent/'verified-model.json'
    verified=json.loads(model_manifest.read_text(encoding='utf-8'))
    if Path(verified['local_model_path']).resolve()!=args.model.resolve():raise ValueError('verified model path differs')
    meta={'started_at':started,'jobs_sha256':sha(args.jobs),'worker_sha256':sha(__file__),'seed':args.seed,'batch':args.batch,
          'model':str(args.model.resolve()),'model_manifest_sha256':sha(model_manifest),
          'teacher_only':True,'student_training_performed':False,'jobs':len(jobs),'resume_rows':len(seen)}
    meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    pending=[j for j in jobs if j['id'] not in seen]
    if not pending:
        meta['finished_at']=now();meta['status']='already_complete';meta_path.write_text(json.dumps(meta,indent=2)+'\n');return
    print(f'teacher_loading jobs={len(pending)}',flush=True)
    try:
        import torch
        from transformers import AutoModelForCausalLM,AutoTokenizer
        torch.manual_seed(args.seed)
        tokenizer=AutoTokenizer.from_pretrained(args.model,local_files_only=True,trust_remote_code=False,padding_side='left')
        if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
        model=AutoModelForCausalLM.from_pretrained(args.model,torch_dtype=torch.bfloat16,attn_implementation='sdpa',local_files_only=True,trust_remote_code=False).to('cuda').eval()
    except BaseException:
        meta.update(status='failed',stopped_at=now(),completed=len(seen),error=traceback.format_exc())
        meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print('finished_at='+meta['stopped_at'],flush=True)
        raise
    import inspect
    supports_last='num_logits_to_keep' in inspect.signature(model.forward).parameters
    print(f'teacher_loaded elapsed={time.monotonic()-start:.1f}s memory_mib={torch.cuda.memory_allocated()/2**20:.0f} last_logits={supports_last}',flush=True)
    groups={}
    for job in pending:
        groups.setdefault((int(job.get('max_new_tokens',1024)),float(job.get('temperature',0.7))),[]).append(job)
    completed=len(seen);tokens_total=0;reasons=Counter();stopping=False
    def stop(signum,frame):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    eos=model.generation_config.eos_token_id
    eos_set=set(eos if isinstance(eos,list) else [eos]);eos_set.add(tokenizer.eos_token_id)
    try:
        with args.out.open('a' if args.resume else 'x',encoding='utf-8',buffering=1) as stream:
            for (maximum,temperature),group in groups.items():
                group.sort(key=lambda j:(len(j['system'])+len(j['prompt']),j['id']))
                pos=0;batch_size=args.batch
                while pos<len(group) and not stopping:
                    batch=group[pos:pos+batch_size]
                    prompts=[tokenizer.apply_chat_template([{'role':'system','content':j['system']},{'role':'user','content':j['prompt']}],tokenize=False,add_generation_prompt=True) for j in batch]
                    encoded=tokenizer(prompts,padding=True,return_tensors='pt').to('cuda');width=encoded.input_ids.shape[1];t0=time.monotonic()
                    options=dict(max_new_tokens=maximum,do_sample=temperature>0,pad_token_id=tokenizer.pad_token_id,use_cache=True)
                    if temperature>0:options.update(temperature=temperature,top_p=0.9,repetition_penalty=1.05)
                    if supports_last:options['num_logits_to_keep']=1
                    try:
                        with torch.inference_mode():sequences=model.generate(**encoded,**options)
                    except torch.cuda.OutOfMemoryError:
                        del encoded;torch.cuda.empty_cache()
                        if batch_size==1:raise
                        batch_size=max(1,batch_size//2);print('teacher_oom_retry batch='+str(batch_size),flush=True);continue
                    elapsed=time.monotonic()-t0
                    for i,job in enumerate(batch):
                        output=sequences[i,width:].tolist();end=next((k for k,v in enumerate(output) if v in eos_set),None)
                        reason='eos' if end is not None else 'length';actual=output[:end] if end is not None else output
                        input_hash,job_hash=expected[job['id']]
                        result={'job_id':job['id'],'task':job.get('task'),'input_sha256':input_hash,'job_sha256':job_hash,
                            'raw_text':tokenizer.decode(actual,skip_special_tokens=True),'finish_reason':reason,
                            'prompt_tokens':int(encoded.attention_mask[i].sum()),'completion_tokens':len(actual),
                            'elapsed_seconds':elapsed/len(batch),'generated_at':now()}
                        stream.write(canonical(result)+'\n');tokens_total+=len(actual);reasons[reason]+=1;completed+=1
                    stream.flush();pos+=len(batch);del encoded,sequences
                    print(f'teacher_done={completed}/{len(jobs)} generated_tokens={tokens_total} reasons={dict(reasons)} elapsed={time.monotonic()-start:.1f}s memory_mib={torch.cuda.max_memory_allocated()/2**20:.0f}',flush=True)
    except BaseException:
        meta.update(status='failed',stopped_at=now(),completed=completed,error=traceback.format_exc());raise
    else:meta.update(status='stopped' if stopping else 'complete',completed=completed,generated_tokens=tokens_total,finish_reasons=dict(reasons),finished_at=now())
    finally:
        meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print('finished_at='+meta.get('finished_at',meta.get('stopped_at',now())),flush=True)


if __name__=='__main__':main()
