"""Persistent producer/collector for ONE existing teacher service; no model imports."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid


def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def textsha(x):return hashlib.sha256(x.encode('utf8')).hexdigest()
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def rows(p):return [json.loads(l) for l in Path(p).read_text(encoding='utf-8-sig').splitlines() if l.strip()]
def atomic(p,x,immutable=False):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);temp=p.with_name('.'+p.name+'.'+uuid.uuid4().hex+'.tmp')
 with temp.open('x',encoding='utf8') as f:f.write(canonical(x)+'\n');f.flush();os.fsync(f.fileno())
 try:
  if immutable:
   try:os.link(temp,p)
   except FileExistsError:
    if load(p)!=x:raise ValueError('immutable record changed: '+str(p))
  else:os.replace(temp,p)
 finally:
  if temp.exists():temp.unlink()
def parent(r):return r.get('parent_document_id') or r.get('parent_id') or r.get('metadata',{}).get('parent_document_id') or r.get('metadata',{}).get('original_work_id') or r.get('id')


class Driver:
 def __init__(self,plan_path,state):
  self.plan_path=Path(plan_path).resolve();self.plan=load(self.plan_path);self.state=Path(state).resolve()
  self.refs={str(self.plan_path):sha(self.plan_path),str(Path(__file__).resolve()):sha(__file__)}
  if self.plan.get('schema')!='teacher-batch-driver-v1':raise ValueError('plan schema')
  self.root=Path(self.plan['workspace_root']).resolve();self.queue=self.path(self.plan['queue']);self.target=self.plan['target_total']
  if type(self.target)!=int or self.target<0:raise ValueError('target_total')
  if not self.state.is_relative_to(self.root) or self.state==self.root:raise ValueError('state outside workspace')
  self.state.mkdir(parents=True,exist_ok=True)
  for name in ('pending','running','done','errors','requests'):(self.queue/name).mkdir(parents=True,exist_ok=True)
  for name in ('accepted','receipts','request-specs','retry-inputs'):(self.state/name).mkdir(exist_ok=True)
  atomic(self.state/'frozen-plan.json',dict(plan_sha256=sha(self.plan_path),plan=self.plan),immutable=True)
  encoder_dir=Path(self.plan.get('encoder_dir',Path(__file__).parent)).resolve();sys.path.insert(0,str(encoder_dir))
  from train_comprehensive_course import encode_dialog,persona_prefix
  self.encode=encode_dialog;self.encoder_code_sha256=sha(encoder_dir/'train_comprehensive_course.py')
  for name in ('train_comprehensive_course.py','course_content_budget.py','migrate_course_checkpoint.py','prompt_contract.py'):
   self.refs[str(encoder_dir/name)]=sha(encoder_dir/name)
  self.prefix=persona_prefix(load(self.bound(self.plan['persona'])))
  vocab=load(self.bound(self.plan['vocab']));vocab=vocab['vocabulary'] if isinstance(vocab,dict) else vocab
  if len(set(vocab))!=len(vocab):raise ValueError('vocab duplicate')
  self.encoder={c:i+2 for i,c in enumerate(vocab)}
  self.baseline=rows(self.bound(self.plan['baseline']));self.base_parents=set();self.base_bodies=set()
  for r in self.baseline:
   pid=parent(r);body=r.get('whitespace_removed_body_sha256') or r.get('normalized_body_sha256') or r.get('whitespace_normalized_sha256') or r.get('compact_body_sha256')
   if not isinstance(pid,str) or not pid or not isinstance(body,str) or len(body)!=64 or pid in self.base_parents:raise ValueError('baseline parent/whitespace hash missing or duplicate')
   self.base_parents.add(pid);self.base_bodies.add(body)
  if len(self.base_bodies)!=len(self.base_parents):raise ValueError('baseline whitespace-normalized body duplicates')
  if self.plan['baseline'].get('rows',len(self.baseline))!=len(self.baseline):raise ValueError('baseline count')
  params=self.plan.get('parameters',dict(batch=12,seed=20261204,repetition_penalty=1.05,enable_thinking=False))
  if params!=dict(batch=12,seed=20261204,repetition_penalty=1.05,enable_thinking=False):raise ValueError('fixed request parameters')
  self.parameters=params;self.batches=[];ids=set();parents=set()
  for pos,b in enumerate(self.plan['batches']):
   identifier=b['id']
   import re
   if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,85}',identifier) or identifier in ids:raise ValueError('batch id')
   ids.add(identifier);jobs=rows(self.bound(b['jobs']));questions=rows(self.bound(b['questions']));qs={parent(q):q for q in questions}
   if len(qs)!=len(questions) or len({j['id'] for j in jobs})!=len(jobs):raise ValueError('duplicate job/question id')
   pids=[parent(j) for j in jobs]
   if any(j.get('temperature',0)!=0 for j in jobs):raise ValueError('frozen teacher policy requires temperature zero')
   if set(pids)!=set(qs) or len(set(pids))!=len(pids) or parents.intersection(pids) or self.base_parents.intersection(pids):raise ValueError('parent identity or Q binding')
   if b.get('parent_ids',pids)!=pids:raise ValueError('frozen parent_ids/order mismatch')
   for q in qs.values():
    if not isinstance(q.get('question'),str) or not q['question'].strip():raise ValueError('prewritten question missing')
    self.encode_check(q['question'],'正文')
   if pos<len(self.plan['batches'])-1 and len(jobs)!=100 or not 1<=len(jobs)<=100:raise ValueError('100 parents per batch; final actual remainder only')
   parents.update(pids)
   self.batches.append(dict(spec=b,jobs=jobs,questions=qs,request=self.request(identifier,self.path(b['jobs']['path']),b['jobs']['sha256'],self.path(b['raw_path']))))
  if len(self.base_parents)<self.target and len(parents)!=self.target-len(self.base_parents):raise ValueError('prewritten unique parent total must exactly match remaining target')
  self.load_journal();self.started=load(self.state/'progress.json').get('started_at',now()) if (self.state/'progress.json').exists() else now()
  self.finished=False
 def path(self,p):
  p=Path(p);p=p if p.is_absolute() else self.root/p;p=p.resolve()
  if p==self.root or not p.is_relative_to(self.root):raise ValueError('path outside workspace: '+str(p))
  return p
 def bound(self,desc):
  p=self.path(desc['path'])
  if sha(p)!=desc['sha256']:raise ValueError('frozen input SHA changed: '+str(p))
  self.refs[str(p)]=desc['sha256']
  return p
 def request(self,identifier,source,source_sha,out):return dict(id=identifier,mode='single',input_path=str(source),input_sha256=source_sha,out_path=str(out),parameters=self.parameters)
 def encode_check(self,q,body):
  from train_comprehensive_course import TASK_LABELS
  if any(t in q or t in body for t in TASK_LABELS):raise ValueError('six_task_marker')
  for c in self.prefix+q+body+'问：答：\n':
   if c not in self.encoder:self.encoder[c]=len(self.encoder)+2
  encoded=self.encode(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=body)]),self.encoder,self.prefix)
  if len(encoded[0])-1>2048:raise ValueError('context2048')
  return len(encoded[0])-1
 def load_journal(self):
  self.accepted={};self.bodies=set(self.base_bodies)
  for p in sorted((self.state/'accepted').glob('*.json')):
   r=load(p);pid=r['parent_document_id'];h=r['whitespace_removed_body_sha256']
   if p.stem!=textsha(pid) or pid in self.base_parents or pid in self.accepted or h in self.bodies:raise ValueError('acceptance journal identity/duplicate')
   if textsha(r['single_paragraph_body'])!=r['single_paragraph_body_sha256'] or textsha(''.join(r['single_paragraph_body'].split()))!=h:raise ValueError('acceptance journal body hash')
   self.accepted[pid]=r;self.bodies.add(h)
 def ensure_request(self,req):
  atomic(self.state/'request-specs'/(req['id']+'.json'),req,immutable=True)
  found=[]
  for phase in ('pending','running','done','errors'):
   p=self.queue/phase/(req['id']+'.json')
   if p.exists():found.append((phase,p))
  for phase,p in found:
   try:other=load(p)
   except FileNotFoundError:return None # service atomic move: retry observation, never republish
   if (other.get('input_sha256')!=req['input_sha256'] or self.path(other['out_path'])!=Path(req['out_path']) or other.get('mode')!='single' or other.get('parameters')!=req['parameters']):raise ValueError('existing request identity differs: '+req['id'])
  if found:return found[0][0]
  if (self.queue/'requests'/req['id']).exists():return None
  raw=Path(req['out_path']);wm=Path(str(raw)+'.meta.json')
  if raw.exists():
   if wm.exists() and load(wm).get('status') in ('complete','already_complete','stopped','failed'):return 'existing-terminal-raw'
   raise RuntimeError('orphan/raw output exists without terminal evidence; refusing overwrite: '+str(raw))
  atomic(self.queue/'pending'/(req['id']+'.json'),req,immutable=True);self.event('submitted',id=req['id'],input_sha256=req['input_sha256']);return 'pending'
 def event(self,event,**values):
  record=dict(at=now(),event=event,**values)
  with (self.state/'events.jsonl').open('a',encoding='utf8') as f:f.write(canonical(record)+'\n');f.flush();os.fsync(f.fileno())
  print(canonical(record),flush=True)
 def receipt(self,identifier,record):atomic(self.state/'receipts'/(identifier+'.json'),record,immutable=True)
 def consume(self,batch,req,jobs):
  rp=self.state/'receipts'/(req['id']+'.json');raw=Path(req['out_path'])
  if rp.exists():
   rec=load(rp)
   if rec['raw_sha256']!=(sha(raw) if raw.exists() else None):raise ValueError('completed raw changed')
   return rec
  expected={j['id']:j for j in jobs};seen={};bad=Counter();duplicates=set();raw_sha=sha(raw) if raw.exists() else None
  if raw.exists():
   for line in raw.read_text(encoding='utf-8-sig').splitlines():
    try:
     r=json.loads(line);jid=r.get('job_id')
     if jid not in expected:bad['unexpected_job']+=1;continue
     if jid in seen:duplicates.add(jid)
     seen[jid]=r
    except (ValueError,AttributeError):bad['malformed_raw_line']+=1
  failures=[];stops=Counter();accepted=[]
  for jid,j in expected.items():
   pid=parent(j);r=seen.get(jid);reason=None
   try:
    if r is None:raise ValueError('missing_raw')
    if jid in duplicates:raise ValueError('duplicate_job_receipt')
    if r.get('job_sha256')!=digest(j) or r.get('input_sha256')!=digest(dict(system=j['system'],prompt=j['prompt'])):raise ValueError('raw_dual_SHA')
    stops[str(r.get('finish_reason'))]+=1
    if r.get('finish_reason')!='eos' or type(r.get('observed_stop_token_id')) is not int or r['observed_stop_token_id'] not in r.get('effective_eos_token_ids',[]):raise ValueError('not_actual_EOS')
    text=r.get('raw_text')
    if not isinstance(text,str) or not text.strip():raise ValueError('empty_body')
    body=text.replace('\r','').replace('\n','').strip();q=batch['questions'][pid];question=q['question'];encoded=self.encode_check(question,body)
    bodysha=textsha(body);compact=textsha(''.join(body.split()))
    if pid in self.accepted:continue # same parent already durably committed; no second count
    if compact in self.bodies:raise ValueError('whitespace_normalized_body_duplicate')
    result=dict(parent_document_id=pid,job_id=jid,request_id=req['id'],question=question,question_sha256=textsha(question),question_source_record=q,
      raw_body=text,raw_body_sha256=textsha(text),single_paragraph_body=body,single_paragraph_body_sha256=bodysha,whitespace_removed_body_sha256=compact,
      explicit_line_adapter='remove CR/LF and outer whitespace only; raw retained',raw_source_path=str(raw),raw_source_sha256=raw_sha,raw_record=r,
      job=j,job_sha256=digest(j),input_sha256=req['input_sha256'],grade=q.get('grade',j.get('metadata',{}).get('grade')),scope=q.get('scope_kind',q.get('scope',j.get('metadata',{}).get('artifact_scope'))),
      prospective_encoded_input_tokens=encoded,actual_eos=True,accepted_at=now(),identity='teacher-distilled-not-independently-content-audited',content_audit_performed=False,student_tokenizer_final_pending=True,training_ready=False,deployment=False)
    atomic(self.state/'accepted'/(textsha(pid)+'.json'),result,immutable=True);self.accepted[pid]=result;self.bodies.add(compact);accepted.append(pid);self.event('accepted_parent',parent=pid,request_id=req['id'],body_sha256=bodysha)
   except (ValueError,KeyError,TypeError) as e:reason=str(e)
   if reason:failures.append(dict(parent_document_id=pid,job_id=jid,reason=reason));bad[reason]+=1
  if raw.exists() and sha(raw)!=raw_sha:raise ValueError('raw changed during consumption')
  record=dict(request_id=req['id'],finished_at=now(),input_sha256=req['input_sha256'],raw_sha256=raw_sha,expected=len(jobs),observed=len(seen),stops=dict(stops),failures=failures,errors=dict(bad),accepted_this_attempt=accepted)
  self.receipt(req['id'],record);self.event('consumed_batch',id=req['id'],expected=len(jobs),stops=dict(stops),failures=len(failures),accepted_total=len(self.accepted));return record
 def retry(self,b,rec):
  # Freeze retry membership from the FIRST receipt. Never shrink an already
  # published retry after a partial success or a restart changes the journal.
  failed={r['parent_document_id'] for r in rec['failures']};jobs=[j for j in b['jobs'] if parent(j) in failed]
  if not jobs:return None,None
  identifier=b['request']['id']+'-retry1';p=self.state/'retry-inputs'/(identifier+'.jsonl');data=''.join(canonical(j)+'\n' for j in jobs)
  if p.exists():
   if p.read_text(encoding='utf8')!=data:raise ValueError('retry subset changed')
  else:
   temp=p.with_suffix('.tmp');temp.write_text(data,encoding='utf8');os.link(temp,p);temp.unlink()
  out=Path(b['request']['out_path']);req=self.request(identifier,p,sha(p),out.with_name(out.stem+'.retry1'+out.suffix));return req,jobs
 def tick(self):
  for p,expected in self.refs.items():
   if sha(p)!=expected:raise ValueError('frozen driver/input source drift: '+p)
  self.load_journal();terminal=True
  if len(self.base_parents)+len(self.accepted)<self.target:
   # All prewritten first attempts are published before waiting for results.
   phases=[self.ensure_request(b['request']) for b in self.batches]
   for b,phase in zip(self.batches,phases):
    if phase not in ('done','errors','existing-terminal-raw'):terminal=False;continue
    rec=self.consume(b,b['request'],b['jobs']);req,jobs=self.retry(b,rec)
    if req is not None and len(self.base_parents)+len(self.accepted)<self.target:
     phase=self.ensure_request(req)
     if phase in ('done','errors','existing-terminal-raw'):self.consume(b,req,jobs)
     else:terminal=False
  self.finished=terminal
  progress=self.summary()
  if progress['status']=='complete' and not (self.state/'completed.json').exists():
   atomic(self.state/'completed.json',dict(finished_at=progress['finished_at'],unique_total=progress['unique_total'],plan_sha256=sha(self.plan_path)),immutable=True)
  atomic(self.state/'progress.json',progress);self.event('progress',**{k:progress[k] for k in ('status','baseline','accepted_new','unique_total','remaining')});return progress
 def summary(self):
  total=len(self.base_parents)+len(self.accepted);status='complete' if total>=self.target else 'shortfall' if self.finished else 'running'
  receipts=[load(p) for p in (self.state/'receipts').glob('*.json')];stops=Counter()
  for rec in receipts:stops.update(rec['stops'])
  finished=load(self.state/'completed.json')['finished_at'] if (self.state/'completed.json').exists() else now() if status!='running' else None
  return dict(started_at=self.started,updated_at=now(),finished_at=finished,status=status,baseline=len(self.base_parents),accepted_new=len(self.accepted),unique_total=total,remaining=max(0,self.target-total),target=self.target,
   attempts_consumed=len(receipts),actual_observed_stop_counts=dict(stops),mechanically_failed_attempt_rows=sum(len(r['failures']) for r in receipts),baseline_grade_counts=dict(Counter(str(r.get('grade')) for r in self.baseline)),baseline_scope_counts=dict(Counter(str(r.get('scope_kind')) for r in self.baseline)),
   actual_grade_counts=dict(Counter(str(r.get('grade')) for r in self.accepted.values())),actual_scope_counts=dict(Counter(str(r.get('scope')) for r in self.accepted.values())),driver_pid=os.getpid(),driver_code_sha256=sha(__file__),encoder_code_sha256=self.encoder_code_sha256,plan_sha256=sha(self.plan_path),retry_limit=1,student_training_started=False,deployment=False,semantic_content_audited=False)
 def run(self,once=False,poll=2.):
  lock=self.state/'driver.lock'
  if lock.exists():
   old=load(lock)
   try:os.kill(old['pid'],0)
   except ProcessLookupError:lock.unlink()
   else:raise RuntimeError('driver already running or lock owner cannot be disproved')
  fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.write(fd,canonical(dict(pid=os.getpid(),started_at=now())).encode());os.close(fd)
  stopping=False;handlers={}
  def request_stop(*_):
   nonlocal stopping
   stopping=True
  for sig in (signal.SIGTERM,signal.SIGINT):handlers[sig]=signal.signal(sig,request_stop)
  try:
   while True:
    report=self.tick()
    if once or report['status']!='running':return report
    if stopping or (self.state/'STOP').exists():report.update(status='stopped',stopped_at=now(),finished_at=now());atomic(self.state/'progress.json',report);return report
    time.sleep(poll)
  except BaseException as e:
   atomic(self.state/'driver-error.json',dict(started_at=self.started,finished_at=now(),status='failed',error_type=type(e).__name__,error=str(e)));raise
  finally:
   for sig,handler in handlers.items():signal.signal(sig,handler)
   lock.unlink()


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--state',type=Path,required=True);p.add_argument('--once',action='store_true');p.add_argument('--detach',action='store_true');p.add_argument('--poll-seconds',type=float,default=2.);a=p.parse_args()
 if a.poll_seconds<=0 or a.poll_seconds>60:raise ValueError('poll seconds must be in (0,60]')
 if a.detach:
  a.state.mkdir(parents=True,exist_ok=True)
  with (a.state/'driver.stdout.log').open('ab',buffering=0) as log:
   child=subprocess.Popen([sys.executable,'-u','-B',str(Path(__file__).resolve()),'--plan',str(a.plan.resolve()),'--state',str(a.state.resolve()),'--poll-seconds',str(a.poll_seconds)],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  atomic(a.state/'launch.meta.json',dict(pid=child.pid,started_at=now(),plan_sha256=sha(a.plan),driver_code_sha256=sha(__file__),start_new_session=True,stdin='DEVNULL',log=str((a.state/'driver.stdout.log').resolve()),model_loaded_by_driver=False));print('driver_pid='+str(child.pid),flush=True);return
 report=Driver(a.plan,a.state).run(a.once,a.poll_seconds);print(canonical(report),flush=True)
 if report['status']=='shortfall':raise SystemExit(2)

if __name__=='__main__':main()
