"""Serial local-file teacher queue. One resident model; fresh worker state per request."""
import argparse
from contextlib import redirect_stdout,redirect_stderr
from datetime import datetime
import gc
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import signal
import threading
import time
import traceback
from types import SimpleNamespace
import uuid

class SourceDriftError(RuntimeError):pass
class RequestStopped(InterruptedError):pass


def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def write_json(path,value):
    """Atomic replacement is restricted to this service's mutable status files."""
    path=Path(path);temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    with temp.open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    os.replace(temp,path)
def strict_json(text):
    def pairs(values):
        result={}
        for key,value in values:
            if key in result:raise ValueError('duplicate JSON key: '+key)
            result[key]=value
        return result
    return json.loads(text,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
def within(value,root):
    path=Path(value)
    if not path.is_absolute():path=root/path
    path=path.resolve()
    if path==root or not path.is_relative_to(root):raise ValueError('path must stay below workspace-root: '+str(path))
    return path


def load_engine(model_path):
    """Only production loader; tests inject a fake and never import torch."""
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer
    tokenizer=AutoTokenizer.from_pretrained(model_path,local_files_only=True,trust_remote_code=False,padding_side='left')
    if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
    model=AutoModelForCausalLM.from_pretrained(model_path,torch_dtype=torch.bfloat16,attn_implementation='sdpa',
                    local_files_only=True,trust_remote_code=False).to('cuda').eval()
    return SimpleNamespace(torch=torch,tokenizer=tokenizer,model=model,stop_requested=False)


def prepare_request(request,filename,root,model):
    if not isinstance(request,dict) or set(request)!={'id','mode','input_path','input_sha256','out_path','parameters'}:raise ValueError('request envelope fields')
    identifier=request['id']
    if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,95}',identifier) or filename!=identifier+'.json':raise ValueError('request id/filename mismatch')
    if request['mode'] not in ('single','stepwise'):raise ValueError('unsupported mode')
    params=request['parameters']
    allowed={'batch','seed','repetition_penalty','enable_thinking'} if request['mode']=='single' else {'batch','seed','enable_thinking'}
    if not isinstance(params,dict) or not set(params)<=allowed:raise ValueError('unsupported request parameter')
    batch=params.get('batch',24);seed=params.get('seed',20261203);penalty=params.get('repetition_penalty',1.05)
    thinking=params.get('enable_thinking',False)
    if type(thinking) is not bool:raise ValueError('enable_thinking must be a strict boolean')
    if request['mode']=='stepwise' and thinking:raise ValueError('stepwise native thinking is not supported; history must remain public nonthinking output')
    if type(batch)!=int or batch<1 or type(seed)!=int or not 0<=seed<2**64:raise ValueError('invalid batch/seed')
    if type(penalty) not in (int,float) or not math.isfinite(penalty) or not 0<penalty<10:raise ValueError('invalid repetition penalty')
    if not isinstance(request['input_path'],str) or not isinstance(request['out_path'],str):raise ValueError('paths must be strings')
    source=within(request['input_path'],root);out=within(request['out_path'],root)
    if not isinstance(request['input_sha256'],str) or not re.fullmatch('[0-9a-f]{64}',request['input_sha256']) or sha(source)!=request['input_sha256']:raise ValueError('input SHA256 mismatch')
    meta=out.with_suffix(out.suffix+'.meta.json') if request['mode']=='single' else out/'run.meta.json'
    if out.exists() or meta.exists():raise FileExistsError('output or worker metadata exists: '+str(out))
    args=argparse.Namespace(model=model,out=out,batch=batch,seed=seed,enable_thinking=thinking)
    if request['mode']=='single':args.jobs=source;args.limit=None;args.resume=False;args.repetition_penalty=float(penalty)
    else:args.trajectories=source
    return args,meta


def gpu_fatal(error):
    message=str(error).lower()
    return any(text in message for text in ('device-side assert','illegal memory access','unspecified launch failure','cuda driver error','context is destroyed'))


class TeacherQueueService:
    def __init__(self,model,queue,workspace_root,loader=load_engine,workers=None,poll_seconds=.25):
        self.root=Path(workspace_root).resolve();self.model=Path(model).resolve();self.queue=within(queue,self.root)
        self.loader=loader;self.workers=workers;self.poll_seconds=poll_seconds
        self.engine=None;self.stop_event=threading.Event();self.session_id=uuid.uuid4().hex
        self.session=self.queue/'sessions'/self.session_id;self.meta=None
    def request_stop(self,*_):
        self.stop_event.set()
        if self.engine is not None:self.engine.stop_requested=True
    def watch_stop(self):
        while not self.stop_event.wait(.1):
            if (self.queue/'STOP').exists():self.request_stop();return
    def event(self,text):
        line=now()+' '+text
        with (self.session/'service.log').open('a',encoding='utf-8',buffering=1) as stream:stream.write(line+'\n')
        print(line,flush=True)
    def save(self):write_json(self.session/'service.meta.json',self.meta)
    def verify_sources(self):
        for path,expected in self.meta['source_refs'].items():
            if sha(path)!=expected:raise SourceDriftError('service source changed during resident session; restart from a frozen code snapshot: '+path)
    def process(self,pending):
        identifier=pending.stem
        # A producer publishes pending/<id>.json atomically. Never accept path IDs.
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,95}',identifier):raise ValueError('unsafe queue filename')
        record=self.queue/'requests'/identifier
        if record.exists():raise FileExistsError('request ID already claimed; choose a fresh ID: '+identifier)
        for state in ('running','done','errors'):
            if (self.queue/state/pending.name).exists():raise FileExistsError('request state already exists: '+identifier)
        record.mkdir();running=self.queue/'running'/pending.name;pending.rename(running)
        status=dict(id=identifier,started_at=now(),status='validating',service_pid=os.getpid(),model_instance_id=self.meta['model_instance_id'],
                    model_load_count=self.meta['model_load_count'],request_file_sha256=sha(running))
        with (record/'request.log').open('x',encoding='utf-8') as stream:stream.write('request_started_at='+status['started_at']+' source_sha256='+status['request_file_sha256']+'\n')
        write_json(record/'status.json',status)
        self.event('request_started id='+identifier)
        destination='errors';fatal=False
        try:
            request=strict_json(running.read_text(encoding='utf-8-sig'))
            if isinstance(request,dict) and isinstance(request.get('parameters'),dict):
                status['requested_enable_thinking']=request['parameters'].get('enable_thinking',False)
                write_json(record/'status.json',status)
            args,worker_meta=prepare_request(request,running.name,self.root,self.model)
            from teacher_course_worker import teacher_generation_contract
            status['teacher_generation_contract']=teacher_generation_contract(self.engine.model,args.enable_thinking)
            if args.out.is_relative_to(self.queue):raise ValueError('worker output must not enter service queue control directories')
            # Code/provenance are fixed for the whole resident model session.
            self.verify_sources()
            if self.stop_event.is_set() or self.engine.stop_requested or (self.queue/'STOP').exists():self.request_stop();raise RequestStopped('service stopping before next worker batch')
            self.engine.stop_requested=False
            context=dict(service_pid=os.getpid(),service_session_id=self.session_id,model_instance_id=self.meta['model_instance_id'],model_load_count=1,request_id=identifier,
                         service_code_sha256=self.meta['service_code_sha'],service_code_sha=self.meta['service_code_sha'],worker_snapshot_hashes=dict(self.meta['source_refs']),
                         rng_policy='manual_seed_at_each_request',service_source_refs=dict(self.meta['source_refs']),
                         service_request_sha256=status['request_file_sha256'],service_input_sha256=request['input_sha256'])
            context['requested_enable_thinking']=args.enable_thinking
            status.update(status='running',mode=request['mode'],input_path=str(args.jobs if request['mode']=='single' else args.trajectories),
                          input_sha256=request['input_sha256'],out_path=str(args.out),seed=args.seed,batch=args.batch,service_context=context)
            write_json(record/'status.json',status)
            with (record/'worker.log').open('x',encoding='utf-8',buffering=1) as stream,redirect_stdout(stream),redirect_stderr(stream):
                print('request_started_at='+status['started_at'],flush=True)
                try:self.workers[request['mode']](args=args,engine=self.engine,service_context=context)
                finally:print('request_finished_at='+now(),flush=True)
            self.verify_sources()
            if sha(args.jobs if request['mode']=='single' else args.trajectories)!=request['input_sha256']:raise ValueError('input changed during request')
            if not worker_meta.exists():raise RuntimeError('worker returned without independent metadata')
            wm=strict_json(worker_meta.read_text(encoding='utf-8'))
            status['worker_status']=wm.get('status')
            if wm.get('status') not in ('complete','already_complete','stopped'):raise RuntimeError('worker returned failed or incomplete metadata')
            if wm.get('status')=='stopped' or self.engine.stop_requested:
                status.update(status='stopped',stopped_at=now())
            else:status['status']='complete';destination='done'
        except BaseException as error:
            status.update(status='stopped' if isinstance(error,RequestStopped) else 'failed',stopped_at=now(),error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc())
            with (record/'request.log').open('a',encoding='utf-8') as stream:stream.write(status['traceback']+'\n')
            fatal=not isinstance(error,Exception) or gpu_fatal(error) or isinstance(error,SourceDriftError)
            if fatal:self.meta['fatal_request_id']=identifier;self.request_stop()
        finally:
            status['finished_at']=now();status['fatal_to_service']=fatal;status['gpu_fatal']=fatal and gpu_fatal(status.get('error',''));write_json(record/'status.json',status)
            with (record/'request.log').open('a',encoding='utf-8') as stream:stream.write('finished_at='+status['finished_at']+' status='+status['status']+'\n')
            target=self.queue/destination/running.name
            if target.exists():raise FileExistsError('refuse replacing archived request: '+str(target))
            running.rename(target)
            self.meta['requests_'+('complete' if destination=='done' else 'failed_or_stopped')]+=1;self.save()
            self.event('request_finished id='+identifier+' status='+status['status'])
            # Drop Python temporaries after a recoverable worker failure; model
            # identity remains unchanged, with no history/KV cache on the service.
            if destination=='errors':
                gc.collect()
                if self.engine is not None and hasattr(self.engine.torch,'cuda'):
                    try:self.engine.torch.cuda.empty_cache()
                    except Exception as error:
                        self.meta['cache_cleanup_error']=str(error);self.meta['fatal_request_id']=identifier;self.request_stop()
        return status
    def run(self,max_requests=None,install_signals=True):
        self.queue.mkdir(parents=True,exist_ok=True)
        lock=self.queue/'service.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        old_handlers={};watcher=None
        try:
            os.write(fd,json.dumps(dict(pid=os.getpid(),session_id=self.session_id,started_at=now())).encode());os.close(fd);fd=None
            self.session.mkdir(parents=True,exist_ok=False)
            for name in ('pending','running','done','errors','requests'):(self.queue/name).mkdir(exist_ok=True)
            manifest=self.model.parent/'verified-model.json'
            paths=[Path(__file__),Path(__file__).with_name('teacher_course_worker.py'),Path(__file__).with_name('teacher_stepwise_worker.py'),Path(__file__).with_name('prompt_contract.py'),manifest]
            self.meta=dict(started_at=now(),status='starting',service_pid=os.getpid(),session_id=self.session_id,model_instance_id=self.session_id+'-model1',
                           model_load_count=0,model_loaded_count=0,requests_complete=0,requests_failed_or_stopped=0,model=str(self.model),workspace_root=str(self.root),
                           service_code_sha=sha(__file__),teacher_only=True,student_training_performed=False,deployment=False)
            self.save();write_json(self.queue/'service.current.json',dict(session_id=self.session_id,meta_path=str(self.session/'service.meta.json')))
            if install_signals:
                for sig in (signal.SIGTERM,signal.SIGINT):old_handlers[sig]=signal.signal(sig,self.request_stop)
            watcher=threading.Thread(target=self.watch_stop,name='teacher-stop-watch',daemon=True);watcher.start()
            if (self.queue/'STOP').exists():self.request_stop()
            if not self.stop_event.is_set():
                verified=strict_json(manifest.read_text(encoding='utf-8'))
                if Path(verified['local_model_path']).resolve()!=self.model:raise ValueError('verified model path mismatch')
                self.meta['source_refs']={str(p.resolve()):sha(p) for p in paths};self.meta['model_manifest_sha256']=sha(manifest);self.save()
                if self.workers is None:self.workers={mode:importlib.import_module(module).main for mode,module in [('single','teacher_course_worker'),('stepwise','teacher_stepwise_worker')]}
                start=time.monotonic();self.event('model_loading')
                self.engine=self.loader(self.model)
                from teacher_course_worker import teacher_generation_contract
                self.meta['teacher_generation_contract']=teacher_generation_contract(self.engine.model)
                self.engine.stop_requested=self.stop_event.is_set();self.meta.update(model_load_count=1,model_loaded_count=1,model_load_elapsed_seconds=time.monotonic()-start,status='running');self.save()
                self.event('model_loaded model_load_count=1 elapsed_seconds='+str(self.meta['model_load_elapsed_seconds']))
            handled=0
            while not self.stop_event.is_set():
                if (self.queue/'STOP').exists():self.request_stop();break
                pending=sorted((self.queue/'pending').glob('*.json'))
                if pending:
                    self.verify_sources()  # refuse to claim with stale imported code
                    self.process(pending[0]);handled+=1
                    if self.engine.stop_requested:self.request_stop()
                    if max_requests is not None and handled>=max_requests:break
                else:self.stop_event.wait(self.poll_seconds)
            self.meta.update(status='failed' if self.meta.get('fatal_request_id') else 'stopped' if self.stop_event.is_set() else 'finished',finished_at=now())
        except BaseException as error:
            if self.meta is not None:self.meta.update(status='failed',stopped_at=now(),finished_at=now(),error=traceback.format_exc())
            raise
        finally:
            try:
                self.request_stop()
                if watcher is not None:watcher.join(timeout=1)
                if self.engine is not None:
                    torch=self.engine.torch;self.engine.model=None;self.engine.tokenizer=None;self.engine=None;gc.collect()
                    try:
                        if hasattr(torch,'cuda'):torch.cuda.empty_cache()
                    except Exception as error:
                        if self.meta is not None:self.meta.update(status='failed',release_error=str(error))
                if self.meta is not None:
                    self.meta['finished_at']=self.meta.get('finished_at',now());self.meta['model_references_dropped_at']=now();self.save();self.event('finished_at='+self.meta['finished_at']+' status='+self.meta['status'])
            finally:
                for sig,handler in old_handlers.items():signal.signal(sig,handler)
                if fd is not None:os.close(fd)
                lock.unlink()
        return self.meta


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',type=Path,required=True);p.add_argument('--queue',type=Path,required=True)
    p.add_argument('--workspace-root',type=Path,required=True);args=p.parse_args()
    TeacherQueueService(args.model,args.queue,args.workspace_root).run()


if __name__=='__main__':main()
