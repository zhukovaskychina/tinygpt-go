"""Private GPU teacher batch inference with complete raw outputs/provenance."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import inspect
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


def effective_eos_token_ids(model,tokenizer):
    """One strict native stop set for generation and observed-token parsing."""
    configured=getattr(model.generation_config,'eos_token_id',None)
    values=[] if configured is None else list(configured) if type(configured) is list else [configured]
    token_eos=getattr(tokenizer,'eos_token_id',None)
    if token_eos is not None:values.append(token_eos)
    if not values or any(type(x) is not int or x<0 for x in values):raise ValueError('effective EOS IDs must be nonnegative strict integers')
    return sorted(set(values))


def verify_native_text_loading_info(info):
    """5.3.0 native text class only permits unused official vision/MTP keys.

    Official Qwen3_5ForCausalLM ignores ^mtp.* and ^model.visual.*. Never
    interpret ignored vision weights as permission for missing text weights.
    """
    required={'missing_keys','unexpected_keys','mismatched_keys','error_msgs'}
    if not isinstance(info,dict) or not required<=set(info):raise ValueError('native text loading evidence fields are required')
    # Actual 5.3.0 LoadStateDictInfo.to_dict returns sets, including tuples of
    # shapes. Preserve every element in deterministic JSON rather than failing
    # to log valid framework info or treating an absent field as an empty set.
    def json_value(value):
        if isinstance(value,(set,frozenset)):return sorted((json_value(x) for x in value),key=canonical)
        if isinstance(value,(list,tuple)):return [json_value(x) for x in value]
        if isinstance(value,dict):return {key:json_value(x) for key,x in value.items()}
        return value
    info=json_value(info)
    report=dict(loader_class='Qwen3_5ForCausalLM',loading_info=info,
                permitted_unused_prefixes=['mtp.','model.visual.'],text_missing_or_mismatch_permitted=False)
    print('teacher_native_loading_info='+canonical(report),flush=True)
    unexpected=info.get('unexpected_keys',[])
    invalid_unexpected=[key for key in unexpected if not isinstance(key,str) or not key.startswith(('mtp.','model.visual.'))]
    if info['missing_keys'] or info['mismatched_keys'] or info['error_msgs'] or info.get('conversion_errors') or invalid_unexpected:
        raise ValueError('native text loading integrity failure: '+canonical(report))
    return report


def load_native_teacher(model_path):
    """One guarded native text loader for single, rolling and resident modes.

    Qwen3.5 distributes a composite config/vision checkpoint; the official text
    class consumes its text_config. No vision processor, remote code or tasks
    affect class selection. Legacy Qwen2/3 keep their original AutoModel path.
    """
    import torch
    from transformers import AutoConfig,AutoModelForCausalLM,AutoTokenizer
    config=AutoConfig.from_pretrained(model_path,local_files_only=True,trust_remote_code=False)
    family=getattr(config,'model_type',None)
    options=dict(torch_dtype=torch.bfloat16,attn_implementation='sdpa',local_files_only=True,trust_remote_code=False)
    model_class=AutoModelForCausalLM
    if family in ('qwen3_5','qwen3_5_text'):
        text_config=getattr(config,'text_config',None) if family=='qwen3_5' else config
        if getattr(text_config,'model_type',None)!='qwen3_5_text':raise ValueError('Qwen3.5 native text_config must be qwen3_5_text')
        from transformers import Qwen3_5ForCausalLM
        model_class=Qwen3_5ForCausalLM;options.update(config=text_config,output_loading_info=True)
    tokenizer=AutoTokenizer.from_pretrained(model_path,local_files_only=True,trust_remote_code=False,padding_side='left')
    if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
    loaded=model_class.from_pretrained(model_path,**options)
    if family in ('qwen3_5','qwen3_5_text'):
        model,info=loaded
        model._teacher_native_loading_info=verify_native_text_loading_info(info)
    else:model=loaded
    model=model.to('cuda').eval()
    return torch,tokenizer,model


def teacher_generation_contract(model,enable_thinking=False):
    """Native model compatibility only; no task-dependent prompts or routing."""
    family=getattr(getattr(model,'config',None),'model_type',None)
    if type(enable_thinking) is not bool:raise ValueError('enable_thinking must be a strict boolean')
    native_thinking=(family in ('qwen3','qwen3_5_text') or
                     family=='qwen3_5' and getattr(getattr(model.config,'text_config',None),'model_type',None)=='qwen3_5_text')
    if enable_thinking and not native_thinking:raise ValueError('native thinking is supported only for qwen3/qwen3_5 native text single requests')
    parameters=inspect.signature(model.forward).parameters if hasattr(model,'forward') else {}
    last=next((name for name in ('logits_to_keep','num_logits_to_keep') if name in parameters),None)
    return {'model_family':family,'chat_template_kwargs':{'enable_thinking':enable_thinking} if native_thinking else {},
            'last_logits_argument':last,'requested_enable_thinking':enable_thinking,
            'raw_decode_skip_special_tokens':not enable_thinking,
            'generation_prefix_convention':'Only generated continuation is raw output; native add_generation_prompt prefix remains in the rendered prompt. No thought/final tags are synthesized or stripped.',
            'thinking_raw_token_policy':'Generated continuation through first observed EOS inclusive; subsequent batch padding excluded' if enable_thinking else 'Historical nonthinking raw contract unchanged: special tokens and observed EOS excluded'}


def parse_args():
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,required=True);p.add_argument('--jobs',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--batch',type=int,default=24);p.add_argument('--limit',type=int)
    p.add_argument('--seed',type=int,default=20261203);p.add_argument('--resume',action='store_true')
    p.add_argument('--repetition-penalty',type=float,default=1.05)
    p.add_argument('--enable-thinking',action='store_true',default=False)
    args=p.parse_args()
    if not 0<args.repetition_penalty<10:raise ValueError('invalid repetition penalty')
    return args


def main(args=None,engine=None,service_context=None):
    if args is None:args=parse_args()
    enable_thinking=getattr(args,'enable_thinking',False)
    if type(enable_thinking) is not bool:raise ValueError('enable_thinking must be a strict boolean')
    if args.batch<1:raise ValueError('batch must be positive')
    started=now();start=time.monotonic();print('teacher_started_at='+started,flush=True)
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
    if args.resume and args.out.exists():
        previous=json.loads(meta_path.read_text(encoding='utf-8')) if meta_path.exists() else {}
        if previous.get('requested_enable_thinking',False) is not enable_thinking:
            raise ValueError('resume generation policy differs; choose a separate output')
    model_manifest=args.model.parent/'verified-model.json'
    verified=json.loads(model_manifest.read_text(encoding='utf-8'))
    if Path(verified['local_model_path']).resolve()!=args.model.resolve():raise ValueError('verified model path differs')
    meta={'started_at':started,'jobs_sha256':sha(args.jobs),'worker_sha256':sha(__file__),'seed':args.seed,'batch':args.batch,
          'model':str(args.model.resolve()),'model_manifest_sha256':sha(model_manifest),
          'teacher_only':True,'student_training_performed':False,'jobs':len(jobs),'resume_rows':len(seen),
          'repetition_penalty':args.repetition_penalty,'model_reused':engine is not None,
          'rng_policy':'torch.manual_seed reset after model acquisition for each request',
          'requested_enable_thinking':enable_thinking,'status':'starting'}
    if service_context is not None:meta['service']=dict(service_context)
    meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    pending=[j for j in jobs if j['id'] not in seen]
    if not pending:
        meta['finished_at']=now();meta['status']='already_complete';meta_path.write_text(json.dumps(meta,indent=2)+'\n');return
    print(f'teacher_acquiring_model jobs={len(pending)} reused={engine is not None}',flush=True)
    try:
        if engine is None:
            torch,tokenizer,model=load_native_teacher(args.model)
        else:
            torch,tokenizer,model=engine.torch,engine.tokenizer,engine.model
        torch.manual_seed(args.seed)
        contract=teacher_generation_contract(model,enable_thinking)
        meta['teacher_generation_contract']=contract
        effective_eos=effective_eos_token_ids(model,tokenizer)
        meta['effective_eos_token_ids']=effective_eos
        if hasattr(model,'_teacher_native_loading_info'):meta['teacher_model_loading_info']=model._teacher_native_loading_info
    except BaseException:
        meta.update(status='failed',stopped_at=now(),completed=len(seen),error=traceback.format_exc())
        meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print('finished_at='+meta['stopped_at'],flush=True)
        raise
    meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    supports_last=contract['last_logits_argument']
    print(f'teacher_model_ready reused={engine is not None} elapsed={time.monotonic()-start:.1f}s memory_mib={torch.cuda.memory_allocated()/2**20:.0f} last_logits={supports_last}',flush=True)
    groups={}
    for job in pending:
        groups.setdefault((int(job.get('max_new_tokens',1024)),float(job.get('temperature',0.7))),[]).append(job)
    completed=len(seen);tokens_total=0;reasons=Counter();stopping=False
    def stop(signum,frame):
        nonlocal stopping
        stopping=True
    previous_handlers={}
    if engine is None:
        for sig in (signal.SIGTERM,signal.SIGINT):
            previous_handlers[sig]=signal.getsignal(sig);signal.signal(sig,stop)
    def stop_requested():return stopping or (engine is not None and engine.stop_requested)
    eos_set=set(effective_eos)
    try:
        with args.out.open('a' if args.resume else 'x',encoding='utf-8',buffering=1) as stream:
            for (maximum,temperature),group in groups.items():
                group.sort(key=lambda j:(len(j['system'])+len(j['prompt']),j['id']))
                pos=0;batch_size=args.batch
                while pos<len(group) and not stop_requested():
                    batch=group[pos:pos+batch_size]
                    prompts=[tokenizer.apply_chat_template([{'role':'system','content':j['system']},{'role':'user','content':j['prompt']}],tokenize=False,add_generation_prompt=True,**contract['chat_template_kwargs']) for j in batch]
                    encoded=tokenizer(prompts,padding=True,return_tensors='pt').to('cuda');width=encoded.input_ids.shape[1];t0=time.monotonic()
                    options=dict(max_new_tokens=maximum,do_sample=temperature>0,pad_token_id=tokenizer.pad_token_id,use_cache=True,
                                 repetition_penalty=args.repetition_penalty,eos_token_id=effective_eos)
                    if temperature>0:options.update(temperature=temperature,top_p=0.9)
                    if supports_last:options[supports_last]=1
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
                        raw_ids=output[:end+1] if end is not None else output
                        input_hash,job_hash=expected[job['id']]
                        result={'job_id':job['id'],'task':job.get('task'),'input_sha256':input_hash,'job_sha256':job_hash,
                            'raw_text':tokenizer.decode(raw_ids if enable_thinking else actual,skip_special_tokens=not enable_thinking),'finish_reason':reason,
                            'prompt_tokens':int(encoded.attention_mask[i].sum()),'completion_tokens':len(actual),
                            'effective_eos_token_ids':effective_eos,'observed_stop_token_id':output[end] if end is not None else None,
                            'elapsed_seconds':elapsed/len(batch),'generated_at':now()}
                        if enable_thinking:
                            result.update(generated_token_ids=raw_ids,generation_prompt_text=prompts[i],
                                generation_prompt_token_ids=encoded.input_ids[i].tolist(),
                                generation_prompt_attention_mask=encoded.attention_mask[i].tolist(),
                                observed_stop_token_id=output[end] if end is not None else None,
                                generated_tokens_including_observed_stop=len(raw_ids),
                                generation_prefix_convention=contract['generation_prefix_convention'],
                                completion_tokens_policy='Generated continuation before first observed EOS; generated_token_ids/raw_text retain that EOS if present')
                        stream.write(canonical(result)+'\n');tokens_total+=len(actual);reasons[reason]+=1;completed+=1
                    stream.flush();pos+=len(batch);del encoded,sequences
                    print(f'teacher_done={completed}/{len(jobs)} generated_tokens={tokens_total} reasons={dict(reasons)} elapsed={time.monotonic()-start:.1f}s memory_mib={torch.cuda.max_memory_allocated()/2**20:.0f}',flush=True)
    except BaseException:
        meta.update(status='failed',stopped_at=now(),completed=completed,error=traceback.format_exc());raise
    else:meta.update(status='stopped' if stop_requested() else 'complete',completed=completed,generated_tokens=tokens_total,finish_reasons=dict(reasons),finished_at=now())
    finally:
        for sig,handler in previous_handlers.items():signal.signal(sig,handler)
        meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print('finished_at='+meta.get('finished_at',meta.get('stopped_at',now())),flush=True)


if __name__=='__main__':main()
