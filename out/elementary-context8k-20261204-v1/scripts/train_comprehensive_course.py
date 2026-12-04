#!/usr/bin/env python3
"""Finite ten-pool course training. No runtime routing, no implicit resampling.

Manifest: {pools:{essay:{path,sha256,rows},...},gates_passed:true,
content_characters:N,replay_ratio:R,excluded_categories:[...]}. Paths are
relative to the manifest. answer_spans is [{message_index,start,end}] with
Unicode character offsets [start,end) into assistant content, never inferred.
--plan-only validates frozen sources/encoding/budget without importing torch.
"""
import argparse
import array
from collections import Counter,defaultdict
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import random
import signal
import sys
import time

from migrate_course_checkpoint import parameter_count
from course_content_budget import ContentAudit, student_budget

BASE_QUOTAS=dict(essay=40,dialogue=24,user_state=20,reading=24,knowledge=24,
                 poetry=12,math=24,reasoning=16,tools=8,cot=8)
LEGACY_MODE='legacy-fixed-quota-v1'
POOL_MEAN_MODE='fixed-pool-mean-v2'
POOL_WEIGHTS={k:v/200 for k,v in BASE_QUOTAS.items()}
TASK_LABELS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')


def now(): return datetime.now().astimezone().isoformat(timespec='seconds')


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''): h.update(block)
    return h.hexdigest()


def save_json(path,payload):
    path=Path(path); temp=path.with_name(path.name+'.partial')
    temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    temp.replace(path)


def quotas(batch):
    if batch<=0 or batch%200: raise ValueError('batch must be a positive multiple of 200')
    return {k:v*(batch//200) for k,v in BASE_QUOTAS.items()}


def budget_plan(inventory,batch,steps=None,mode=LEGACY_MODE):
    if set(inventory)!=set(BASE_QUOTAS) or any(type(n) is not int or n<1 for n in inventory.values()):
        raise ValueError('exactly ten positive integer pool inventories required')
    if mode==POOL_MEAN_MODE:
        if batch is not None:raise ValueError('pool-mean batch is derived from inventory and steps; omit --batch')
        if steps is not None and (type(steps) is not int or not 1<=steps<=min(inventory.values())):
            raise ValueError('pool-mean steps must be an integer in [1,min(pool rows)]')
        q={k:None if steps is None else (inventory[k]+steps-1)//steps for k in BASE_QUOTAS}
        return dict(mode=mode,schema='balanced-course-schedule-v2',resume_supported=False,
                    batch=None if steps is None else sum(q.values()),quotas=q,
                    pool_weights=POOL_WEIGHTS.copy(),
                    row_coefficients={k:None if steps is None else POOL_WEIGHTS[k]/q[k] for k in q},
                    feasible_steps=[1,min(inventory.values())],steps=steps,
                    pools={k:dict(rows=inventory[k],quota=q[k],
                        visits=None if steps is None else steps*q[k],
                        epochs=None if steps is None else steps*q[k]/inventory[k],
                        second_pass_rows=None if steps is None else steps*q[k]-inventory[k],
                        first_pass_tail=None if steps is None else inventory[k]%q[k]) for k in q},
                    tail_policy='Complete shuffled first pass then explicit shuffled partial second pass; fixed full updates. Second-pass fraction may approach one.')
    if mode!=LEGACY_MODE:raise ValueError('unknown training mode')
    if batch is None:batch=200
    q=quotas(batch)
    low=max(math.ceil(inventory[k]/q[k]) for k in q)
    high=min(2*inventory[k]//q[k] for k in q)
    if any(inventory[k]<=0 for k in q) or low>high: raise ValueError(f'no common finite budget: feasible [{low},{high}]')
    if steps is not None and not low<=steps<=high:
        raise ValueError(f'steps={steps} outside [{low},{high}]; every selected row needs 1..2 visits')
    return dict(mode=mode,resume_supported=False,batch=batch,quotas=q,feasible_steps=[low,high],steps=steps,
                pool_weights=POOL_WEIGHTS.copy(),row_coefficients={k:1/batch for k in q},
                pools={k:dict(rows=inventory[k],quota=q[k],visits=None if steps is None else steps*q[k],
                              epochs=None if steps is None else steps*q[k]/inventory[k],
                              second_pass_rows=None if steps is None else steps*q[k]-inventory[k],
                              first_pass_tail=inventory[k]%q[k]) for k in q},
                tail_policy='Complete first pass, then explicit shuffled partial second pass; no partial update.')


def weighted_objective(torch,objective,samples,plan):
    if plan['mode']==LEGACY_MODE:return objective.sum()/plan['batch']
    coefficients=objective.new_tensor([plan['row_coefficients'][k] for k,i in samples])
    return (objective*coefficients).sum()


def require_replay_provenance(corpora):
    if any(not getattr(c,'source_table',None) or any(s.get('replay_class') not in ('old','new')
           for s in c.source_table) for c in corpora.values()):
        raise ValueError('formal pool-mean provenance requires frozen source-SHA old/new classifications for every row')


def replay_accounting(corpora,queues,plan):
    sources={};mass=defaultdict(float);visits=Counter();unique=Counter()
    for k,c in corpora.items():
        table=getattr(c,'source_table',[dict(sha256='unknown',replay_class='unknown')])
        indices=getattr(c,'source_indices',None)
        for i,n in enumerate(queues[k].exposure):
            source=table[indices[i] if indices is not None else 0];digest=source['sha256'];cls=source['replay_class']
            item=sources.setdefault(digest,dict(replay_class=cls,unique_selected_rows=0,visited_unique_rows=0,
                                                  visits=0,objective_coefficient_mass=0.))
            if item['replay_class']!=cls:raise ValueError('source SHA has conflicting replay classifications')
            item['unique_selected_rows']+=1;item['visited_unique_rows']+=int(n>0);item['visits']+=n
            coefficient=n*plan['row_coefficients'][k]
            item['objective_coefficient_mass']+=coefficient
            mass[cls]+=coefficient;visits[cls]+=n;unique[cls]+=1
    total=sum(mass.values());raw=sum(visits.values());selected=sum(unique.values());known=not mass['unknown']
    return dict(source_sha256=sources,total_objective_coefficient_mass=total,total_visits=raw,
        unknown_objective_coefficient_mass=mass['unknown'],
        weighted_old_replay_share=mass['old']/total if total and known else None,
        raw_old_visit_share=visits['old']/raw if raw and known else None,
        unique_selected_old_row_share=unique['old']/selected if selected and not unique['unknown'] else None,
        class_objective_coefficient_mass=dict(mass),class_visits=dict(visits),
        note='Actual committed visits times fixed row coefficients, NOT declared replay_ratio, realized loss or gradient contribution.')


class FiniteQueue:
    def __init__(self,n,visits,seed):
        if not n<=visits<=2*n: raise ValueError('finite queue requires n<=visits<=2n')
        rng=random.Random(seed); first=list(range(n)); second=list(range(n))
        rng.shuffle(first); rng.shuffle(second)
        self.order=array.array('I',first+second[:visits-n])
        self.exposure=bytearray(n)


def persona_prefix(p):
    if any(not isinstance(p.get(k),str) or not p[k] for k in ['name','city','grade','father']):
        raise ValueError('persona needs name/city/grade/father')
    prefix=f"角色：我叫{p['name']}，在{p['city']}上小学{p['grade']}。我爸爸叫{p['father']}。\n"
    reject_task_markers(prefix,'persona prefix')
    return prefix


def reject_task_markers(text,where):
    for marker in TASK_LABELS:
        if marker in text:raise ValueError(f'{where}: forbidden task marker {marker}')


def encode_dialog(row,encoder,prefix):
    messages=row.get('messages',[])
    if not messages or len(messages)%2: raise ValueError('complete user/assistant pairs required')
    # Reject every message before the first tokenizer lookup, including later
    # turns, assistant prose/JSON and quoted markers. Metadata is never encoded.
    reject_task_markers(prefix,'final prefix')
    for i,m in enumerate(messages):
        expected='assistant' if i%2 else 'user';text=m.get('content')
        if m.get('role')!=expected or not isinstance(text,str) or not text.strip() or '\r' in text or '\n' in text:
            raise ValueError(f'invalid Go dialog message {i}; embedded newline is unsupported')
        reject_task_markers(text,f'messages[{i}]')
    ids=[0]; mask=bytearray([0]); stop=[]; spans=row.get('answer_spans',[]); aux=[]
    def append(text,supervise):
        reject_task_markers(text,'tokenizer input')
        ids.extend(encoder[c] for c in text); mask.extend([int(supervise)]*len(text))
    append(prefix,False)
    starts={}
    for i,m in enumerate(messages):
        text=m['content']
        append('答：' if i%2 else '问：',False); starts[i]=len(ids)
        append(text+'\n',bool(i%2))
        if i%2: stop.append(len(ids)-1)
    for span in spans:
        mi,start,end=span['message_index'],span['start'],span['end']
        if any(type(x)!=int for x in (mi,start,end)) or mi<0 or mi>=len(messages) or mi%2!=1:
            raise ValueError('answer span must reference assistant message')
        if not 0<=start<end<=len(messages[mi]['content']): raise ValueError('answer span offsets invalid')
        aux.extend(range(starts[mi]+start,starts[mi]+end))
    if len(set(aux))!=len(aux): raise ValueError('overlapping answer spans')
    ids.append(1); mask.append(1); stop.append(len(ids)-1)
    return ids,mask,aux,stop


class Corpus:
    """Compact contiguous arrays. No 40M-element Python integer list retained."""
    def __init__(self,path,encoder,prefix,context,global_ids,content_audit=None,source_registry=None):
        self.ids=array.array('I'); self.mask=bytearray(); self.aux=bytearray(); self.stop=bytearray()
        self.offsets=array.array('Q',[0]); self.row_ids=[]; self.origins=[]; self.facts=[]
        self.source_table=[]; self.source_indices=array.array('I'); source_slots={}
        self.characters=0; self.supervised=0; self.turns=Counter(); self.content_audit=ContentAudit()
        with Path(path).open(encoding='utf-8') as f:
            for lineno,line in enumerate(f,1):
                if not line.strip(): raise ValueError(f'{path}:{lineno}: empty row')
                row=json.loads(line); rid=row.get('id')
                provenance=row.get('package_source',{});digest=provenance.get('sha256','unknown')
                if source_registry is not None:
                    original_sha=provenance.get('original_row_sha256','')
                    if (digest not in source_registry or type(provenance.get('line')) is not int or provenance['line']<1 or
                            len(original_sha)!=64 or any(ch not in '0123456789abcdef' for ch in original_sha)):
                        raise ValueError(f'{path}:{lineno}: invalid frozen row/source provenance')
                    source=source_registry[digest]
                    if provenance.get('path') not in source.get('paths',[source.get('path')]) or source.get('replay_class') not in ('old','new','unknown'):
                        raise ValueError(f'{path}:{lineno}: source registry provenance mismatch')
                    cls=source['replay_class']
                else:cls='unknown'
                if digest not in source_slots:
                    source_slots[digest]=len(self.source_table)
                    self.source_table.append(dict(sha256=digest,replay_class=cls))
                self.source_indices.append(source_slots[digest])
                if not isinstance(rid,str) or not rid or rid in global_ids: raise ValueError(f'{path}:{lineno}: missing/duplicate global row id')
                global_ids.add(rid)
                try: ids,mask,aux,stop=encode_dialog(row,encoder,prefix)
                except (KeyError,ValueError) as e: raise ValueError(f'{path}:{lineno}: {e}') from e
                if len(ids)-1>context: raise ValueError(f'{path}:{lineno}: {len(ids)-1} inputs exceed context {context}')
                av=bytearray(len(ids)); sv=bytearray(len(ids))
                for i in aux: av[i]=1
                for i in stop: sv[i]=1
                self.ids.extend(ids); self.mask.extend(mask); self.aux.extend(av); self.stop.extend(sv)
                self.offsets.append(len(self.ids)); self.row_ids.append(rid)
                self.origins.append(str(row.get('source_document_id') or row.get('original_work_id') or rid))
                self.facts.append(str(row.get('fact_id') or row.get('fact_scene') or rid))
                self.characters+=sum(len(m['content']) for m in row['messages'])
                self.content_audit.add(row)
                if content_audit is not None:content_audit.add(row)
                self.supervised+=sum(mask); self.turns[len(row['messages'])//2]+=1
    def __len__(self): return len(self.offsets)-1
    def length(self,i): return self.offsets[i+1]-self.offsets[i]-1


def row_objective(torch,logits,targets,mask,aux,stop,aux_weight):
    """All reductions are per row before quota weighting; padding is excluded.

    The convex row mixture keeps coefficients summing to one for every pool.
    Metrics retain raw CE, answer CE and stop CE separately. No stop penalty.
    """
    import torch.nn.functional as F
    ce=F.cross_entropy(logits.transpose(1,2),targets,reduction='none')
    count=mask.sum(1); acount=aux.sum(1); scount=stop.sum(1)
    base=(ce*mask).sum(1)/count.clamp_min(1)
    answer=(ce*aux).sum(1)/acount.clamp_min(1)
    stopce=(ce*stop).sum(1)/scount.clamp_min(1)
    stopcorrect=((logits.argmax(-1)==targets)*stop).sum(1)
    w=aux_weight*(acount>0).to(ce.dtype)
    objective=(base+w*answer)/(1+w)
    return objective,dict(ce=base,aux=answer,aux_rows=(acount>0),stop_ce=stopce,
                          supervised_tokens=count,answer_tokens=acount,stop_tokens=scount,
                          stop_correct=stopcorrect,ce_coefficient=1/(1+w),aux_coefficient=w/(1+w))


def tensors(torch,corpora,samples,device):
    length=max(corpora[k].length(i) for k,i in samples); n=len(samples)
    x=torch.zeros((n,length),dtype=torch.long); y=torch.zeros_like(x)
    mask=torch.zeros_like(x,dtype=torch.bool); aux=torch.zeros_like(mask); stop=torch.zeros_like(mask)
    for r,(k,i) in enumerate(samples):
        c=corpora[k]; a,b=c.offsets[i],c.offsets[i+1]; size=b-a-1
        x[r,:size]=torch.tensor(c.ids[a:b-1],dtype=torch.long)
        y[r,:size]=torch.tensor(c.ids[a+1:b],dtype=torch.long)
        for target,source in [(mask,c.mask),(aux,c.aux),(stop,c.stop)]:
            target[r,:size]=torch.tensor(source[a+1:b],dtype=torch.bool)
    return tuple(a.to(device) for a in (x,y,mask,aux,stop))


def exposure_report(corpora,queues,out,row_ids_prefix='',plan=None):
    result={}
    for k,c in corpora.items():
        q=queues[k]; counts=Counter(q.exposure); docs=Counter(); facts=Counter()
        docmass=defaultdict(float);factmass=defaultdict(float)
        coefficient=plan['row_coefficients'][k] if plan else None
        for i,n in enumerate(q.exposure):
            docs[c.origins[i]]+=n; facts[c.facts[i]]+=n
            if coefficient is not None:
                docmass[c.origins[i]]+=n*coefficient;factmass[c.facts[i]]+=n*coefficient
        (out/f'{k}.exposure.u8').write_bytes(q.exposure)
        save_json(out/f'{k}.origin-exposure.json',dict(documents=docs,facts=facts,
                  document_objective_coefficient_mass=dict(docmass),fact_objective_coefficient_mass=dict(factmass)))
        result[k]=dict(rows=len(c),visits=sum(q.exposure),distribution=dict(counts),
                       exposure_sha256=hashlib.sha256(q.exposure).hexdigest(),
                       exposure_file=f'{k}.exposure.u8',row_ids_file=row_ids_prefix+f'{k}.row-ids.json',
                       fixed_coefficient_per_visit=coefficient,
                       row_cumulative_coefficient='uint8 exposure times fixed_coefficient_per_visit; repeated rows may have twice the mass',
                       objective_coefficient_mass=None if coefficient is None else sum(q.exposure)*coefficient,
                       row_order='JSONL order, zero based, one uint8 exposure per row')
    save_json(out/'exposure.json',result)
    if plan:save_json(out/'replay-exposure.json',replay_accounting(corpora,queues,plan))
    return result


def validate_output_directory(out):
    out=Path(out)
    if out.resolve()==(Path(__file__).resolve().parents[1]/'out').resolve():
        raise ValueError('production out root is forbidden; use a new experiment subdirectory')
    if out.exists():raise FileExistsError(f'refusing existing output/production directory: {out}')


def validate_formal_gate(manifest,characters,cfg,actual_parameters=None):
    budget=student_budget(cfg,actual_parameters)
    if (manifest.get('gates_passed') is not True or type(characters) is not int or
            characters<budget['minimum_semantic_content_characters']):
        raise ValueError(f"formal training gate: audited gates_passed=true and >= {budget['minimum_semantic_content_characters']} deduplicated complete semantic-row content characters required for {budget['actual_student_parameters']} actual student parameters")
    if cfg['context']<2048 or (cfg['dim'],cfg['layers'],cfg['heads'])!=(384,9,12) or not cfg.get('gelu'):
        raise ValueError('formal student must be D384/L9/H12/GELU/context>=2048')


class StopController:
    """Signals request a stop; they never interrupt optimizer/ledger commit."""
    def __init__(self):self.requested=False;self.signum=None
    def request(self,signum=None,frame=None):self.requested=True;self.signum=signum


class UpdateBoundary:
    def __init__(self):self.phase='idle'
    @property
    def unsafe(self):return self.phase in ('optimizer','commit')
    def run(self,stopper,backward,optimize,commit):
        if stopper.requested:return False
        self.phase='backward';backward()
        self.phase='optimizer';optimize()
        self.phase='commit';commit()
        self.phase='idle';return True


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--manifest',required=True); ap.add_argument('--init',required=True)
    ap.add_argument('--persona',required=True); ap.add_argument('--out',required=True)
    ap.add_argument('--steps',type=int); ap.add_argument('--batch',type=int)
    ap.add_argument('--mode',choices=[LEGACY_MODE,POOL_MEAN_MODE])
    ap.add_argument('--resume',help='Unsupported: exact Adam/RNG/queue resume is not implemented')
    ap.add_argument('--microbatch',type=int,default=4); ap.add_argument('--seed',type=int,default=20261203)
    ap.add_argument('--max-microbatch-attention',type=int)
    ap.add_argument('--lr',type=float,default=1e-4); ap.add_argument('--answer-aux-weight',type=float,default=.5)
    ap.add_argument('--log-every',type=int,default=50); ap.add_argument('--save-every',type=int,default=500)
    ap.add_argument('--device',default='cuda'); ap.add_argument('--plan-only',action='store_true')
    ap.add_argument('--verify-only',action='store_true')
    args=ap.parse_args()
    if args.resume is not None:raise ValueError('resume_supported=false; --init starts a new experiment, not exact continuation')
    if args.microbatch<1 or not 1<=args.log_every<=500 or args.save_every<1: raise ValueError('invalid microbatch/log/save interval')
    if args.max_microbatch_attention is not None and args.max_microbatch_attention<1:raise ValueError('invalid attention element budget')
    if not math.isfinite(args.answer_aux_weight) or args.answer_aux_weight<0 or not math.isfinite(args.lr) or args.lr<=0:
        raise ValueError('invalid loss weight/lr')
    out=Path(args.out)
    validate_output_directory(out)
    manifest_path=Path(args.manifest); manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    mode=manifest.get('training_mode',LEGACY_MODE)
    if args.mode is not None and args.mode!=mode:raise ValueError('CLI/manifest training mode mismatch')
    args.mode=mode
    if mode==POOL_MEAN_MODE and manifest.get('schema')!='balanced-course-package-v2':
        raise ValueError('pool-mean requires explicit balanced-course-package-v2 schema')
    registry=manifest.get('source_registry',{}) if mode==POOL_MEAN_MODE else None
    checkpoint=json.loads(Path(args.init).read_text(encoding='utf-8')); cfg=checkpoint['config']
    if checkpoint.get('byte_fallback'): raise ValueError('byte fallback not supported')
    if len(checkpoint['weights'])!=parameter_count(cfg): raise ValueError('initialization flat layout has wrong parameter count')
    vocab=list(checkpoint['vocabulary'])
    if len(set(vocab))!=len(vocab) or len(vocab)+2!=cfg['vocab_size']: raise ValueError('invalid vocabulary')
    encoder={c:i+2 for i,c in enumerate(vocab)}
    p=json.loads(Path(args.persona).read_text(encoding='utf-8')); prefix=persona_prefix(p)
    pools=manifest['pools']
    if set(pools)!=set(BASE_QUOTAS): raise ValueError('manifest must contain exactly ten named pools')
    corpora={}; sources={}; ids=set(); content_audit=ContentAudit()
    for k in BASE_QUOTAS:
        desc=pools[k]; path=(manifest_path.parent/desc['path']).resolve()
        digest=sha(path)
        if digest!=desc['sha256']: raise ValueError(f'{k}: frozen source SHA mismatch')
        corpus=Corpus(path,encoder,prefix,cfg['context'],ids,content_audit,registry)
        if len(corpus)!=desc['rows']: raise ValueError(f'{k}: row count mismatch')
        corpora[k]=corpus; sources[k]=dict(path=str(path),sha256=digest,rows=len(corpus),
                                          content_characters=corpus.characters,supervised_tokens=corpus.supervised,
                                          dialogue_turn_distribution=dict(corpus.turns))
        sources[k]['content_budget']=corpus.content_audit.report()
        print(f'validated_pool={k} rows={len(corpus)} characters={corpus.characters}',flush=True)
    inventory={k:len(c) for k,c in corpora.items()}; plan=budget_plan(inventory,args.batch,args.steps,mode)
    if mode==POOL_MEAN_MODE and manifest.get('plan',{}).get('steps') not in (None,args.steps):
        raise ValueError('steps differ from frozen packaged pool-mean schedule')
    characters=sum(c.characters for c in corpora.values())
    if manifest.get('content_characters')!=characters: raise ValueError('manifest content_characters differs from actual')
    content_report=content_audit.report()
    model_budget=student_budget(cfg,len(checkpoint['weights']))
    if 'student_budget' in manifest and any(manifest['student_budget'].get(k)!=model_budget[k] for k in
            ('actual_student_parameters','minimum_semantic_content_characters','student_config','gelu')):
        raise ValueError('packaged projected student budget differs from actual migrated initialization')
    for field in ('semantic_content_characters','gate_semantic_content_characters'):
        if field in manifest and manifest[field]!=content_report[field]:raise ValueError(f'manifest {field} differs from actual')
    out.mkdir(parents=True)
    save_json(out/'content-reuse-ledger.json',content_audit.ledger())
    for k,c in corpora.items():
        save_json(out/f'{k}.row-ids.json',c.row_ids)
        (out/f'{k}.source-indices.u32').write_bytes(c.source_indices.tobytes())
        save_json(out/f'{k}.source-map.json',dict(sources=c.source_table,indices_file=f'{k}.source-indices.u32',
                  indices_byteorder=sys.byteorder,row_order='Same JSONL order as row-ids; unsigned 32 bit source table index'))
    frozen=dict(manifest=dict(path=str(manifest_path),sha256=sha(manifest_path)),sources=sources,
                init=dict(path=args.init,sha256=sha(args.init)),persona=dict(path=args.persona,sha256=sha(args.persona)),
                vocabulary_sha256=hashlib.sha256(''.join(vocab).encode()).hexdigest(),
                code_sha256=sha(__file__),model_code_sha256=sha(Path(__file__).resolve().parents[1]/'tools/torch_gpt.py'),
                content_budget_code_sha256=sha(Path(__file__).with_name('course_content_budget.py')),
                deployment=False,plan=plan,content_characters=characters,configuration=vars(args),
                content_budget=content_report,student_budget=model_budget,
                effective_loss='sum per-row existing convex CE/answeraux objective times plan.row_coefficients[pool]; NOT fixed realized loss or gradient share',
                training_mode=mode,resume_supported=False,initialization_identity='weights only; new Adam/RNG/finite queues, not exact resume',
                declared_replay_ratio_unverified=manifest.get('replay_ratio'),source_registry=registry,
                excluded_categories=manifest.get('excluded_categories'))
    save_json(out/'frozen.json',frozen)
    if args.plan_only:
        print(json.dumps(plan,ensure_ascii=False),flush=True); return
    if args.verify_only:
        import unittest
        suite=unittest.TestSuite([unittest.defaultTestLoader.discover(str(Path(__file__).parent),pattern=pattern)
              for pattern in ('test_train_comprehensive_course.py','test_balanced_pool_mean.py')])
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful(): raise RuntimeError('verification failed')
        save_json(out/'verification.json',dict(tests=result.testsRun,skipped=len(result.skipped),
                  available_checks_passed=True,numerical_verification_complete=not bool(result.skipped),
                  formal_training_authorized=False,deployment=False)); return
    if args.steps is None: raise ValueError('training requires explicit steps after plan review')
    validate_formal_gate(manifest,content_report['gate_semantic_content_characters'],cfg,len(checkpoint['weights']))
    if mode==POOL_MEAN_MODE:require_replay_provenance(corpora)
    for desc in sources.values():
        if sha(desc['path'])!=desc['sha256']: raise ValueError('frozen source changed during encoding')
    train(args,cfg,vocab,checkpoint,corpora,frozen,out)


def train(args,cfg,vocab,checkpoint,corpora,frozen,out):
    # Write lifecycle evidence before optional imports, device allocation or Adam.
    started=now(); clock=time.monotonic(); step=0; lastloss=None
    stopper=StopController(); boundary=UpdateBoundary(); queues=None; model=None; plan=None
    stats={k:defaultdict(float) for k in corpora}
    meta=dict(frozen,started_at=started,status='starting',series='mixed',steps=0,
              final_loss=None,dtype='fp32',deployment=False,resume_supported=False,
              last_complete_checkpoint=frozen.get('init'),checkpoint_steps=0)
    save_json(out/'run.meta.json',meta)
    print(f'started_at={started} status=starting',flush=True)
    handlers={s:signal.getsignal(s) for s in (signal.SIGTERM,signal.SIGINT)}
    for signum in handlers:signal.signal(signum,stopper.request)
    def save_checkpoint(path):
        if path.exists():raise FileExistsError(path)
        snapshot=out/(path.stem+'.ledger');snapshot.mkdir()
        ledger=exposure_report(corpora,queues,snapshot,row_ids_prefix='../',plan=plan)
        staged=Path(str(path)+'.partial')
        if staged.exists():raise FileExistsError(staged)
        write_checkpoint(staged,cfg,''.join(vocab),model.flat());staged.replace(path)
        proof=dict(path=str(path),sha256=sha(path))
        save_json(str(path)+'.meta.json',dict(meta,steps=step,final_loss=lastloss,
                  saved_at=now(),checkpoint_sha256=proof['sha256'],
                  last_complete_checkpoint=proof,checkpoint_steps=step,
                  exposure_directory=snapshot.name,exposure=ledger,pool_statistics=stats,
                  actual_replay_accounting=replay_accounting(corpora,queues,plan)))
        meta.update(last_complete_checkpoint=proof,checkpoint_steps=step)
        save_json(out/'run.meta.json',meta)
        return proof
    try:
        import torch
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT,write_checkpoint
        if args.device.startswith('cuda') and not torch.cuda.is_available():raise RuntimeError('CUDA unavailable')
        torch.manual_seed(args.seed)
        model=GPT(cfg).to(args.device);model.load_flat(checkpoint['weights']);model.train()
        actual_params=sum(p.numel() for p in model.parameters())
        student_budget(cfg,actual_params)
        if actual_params!=len(checkpoint['weights']):raise ValueError('Torch parameters differ from actual initialization')
        optimizer=torch.optim.Adam(model.parameters(),lr=args.lr)
        mode=getattr(args,'mode',LEGACY_MODE)
        plan=budget_plan({k:len(c) for k,c in corpora.items()},
                         None if mode==POOL_MEAN_MODE else args.batch,args.steps,mode)
        if mode==POOL_MEAN_MODE:require_replay_provenance(corpora)
        q=plan['quotas']
        queues={k:FiniteQueue(len(c),args.steps*q[k],args.seed+j) for j,(k,c) in enumerate(corpora.items())}
        meta.update(status='running',params=sum(p.numel() for p in model.parameters()),plan=plan,
                    actual_update_rows=plan['batch'],training_mode=mode)
        save_json(out/'run.meta.json',meta)
        try:
            with (out/'progress.jsonl').open('x',encoding='utf-8') as progress:
                for update in range(args.steps):
                    if stopper.requested:break
                    samples=[(k,i) for k in corpora for i in queues[k].order[update*q[k]:(update+1)*q[k]]]
                    samples.sort(key=lambda s:corpora[s[0]].length(s[1]))
                    pending={'stats':{k:defaultdict(float) for k in corpora},'loss':0.}
                    def backward():
                        optimizer.zero_grad(set_to_none=True)
                        from context8k_runtime import adaptive_chunks
                        for selected in adaptive_chunks(samples,corpora,args.microbatch,getattr(args,'max_microbatch_attention',None)):
                            x,y,mask,aux,stop=tensors(torch,corpora,selected,args.device)
                            objective,metrics=row_objective(torch,model(x),y,mask,aux,stop,args.answer_aux_weight)
                            loss=weighted_objective(torch,objective,selected,plan)
                            if not torch.isfinite(loss):raise FloatingPointError('nonfinite loss')
                            loss.backward();pending['loss']+=loss.detach().item()
                            values={k:v.detach().cpu().tolist() for k,v in metrics.items()}
                            objs=objective.detach().cpu().tolist()
                            for j,(k,i) in enumerate(selected):
                                s=pending['stats'][k];s['rows']+=1;s['objective_sum']+=objs[j]
                                for key in ['ce','stop_ce','supervised_tokens','answer_tokens','stop_tokens','stop_correct',
                                            'ce_coefficient','aux_coefficient']:
                                    s[key+'_sum']+=values[key][j]
                                s['aux_sum']+=values['aux'][j];s['aux_rows']+=values['aux_rows'][j]
                                coefficient=plan['row_coefficients'][k]
                                s['objective_coefficient_sum']+=coefficient
                                s['weighted_objective_sum']+=coefficient*objs[j]
                                for key in ('ce','aux','stop_ce','ce_coefficient','aux_coefficient'):
                                    s['weighted_'+key+'_sum']+=coefficient*values[key][j]
                                s['objective_ce_contribution_sum']+=coefficient*values['ce'][j]*values['ce_coefficient'][j]
                                s['objective_aux_contribution_sum']+=coefficient*values['aux'][j]*values['aux_coefficient'][j]
                                s['objective_extra_stop_loss_sum']+=0. # stop CE is diagnostic only
                                source_table=getattr(corpora[k],'source_table',None)
                                source_indices=getattr(corpora[k],'source_indices',None)
                                cls=source_table[source_indices[i]]['replay_class'] if source_table and source_indices is not None else 'unknown'
                                s[cls+'_source_rows']+=1;s[cls+'_source_objective_coefficient_mass']+=coefficient
                        pending['norm']=torch.nn.utils.clip_grad_norm_(model.parameters(),1.0,error_if_nonfinite=True).item()
                    def commit():
                        nonlocal step,lastloss
                        for k,i in samples:queues[k].exposure[i]+=1
                        for k,s in pending['stats'].items():
                            for key,val in s.items():stats[k][key]+=val
                        step=update+1;lastloss=pending['loss']
                        meta.update(steps=step,final_loss=lastloss)
                    if not boundary.run(stopper,backward,optimizer.step,commit):break
                    if step==1 or step%args.log_every==0 or step==args.steps:
                        record=dict(step=step,loss=lastloss,elapsed=time.monotonic()-clock,gradient_norm=pending['norm'],
                                    timestamp=now(),pools=pending['stats'],
                                    realized_objective_loss_share={k:s['weighted_objective_sum']/lastloss if lastloss else None
                                                                   for k,s in pending['stats'].items()},
                                    note='Per-pool gradient norms are not measured; coefficient mass is not gradient contribution.')
                        progress.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+'\n');progress.flush()
                        print(f'step={step} loss={lastloss:.6f} elapsed={record["elapsed"]:.1f}s',flush=True)
                        save_json(out/'pool-statistics.json',stats)
                    if step%args.save_every==0:save_checkpoint(out/f'course.step{step}.json')
        except KeyboardInterrupt:
            # Signals use the flag above; a library-raised KeyboardInterrupt may
            # still occur inside an optimizer. Such weights must never export.
            stopper.request()
        if stopper.requested:
            meta.update(status='stopped',stopped_at=now(),unsafe_partial_update=boundary.unsafe,
                        interrupted_phase=boundary.phase)
            if not boundary.unsafe:save_checkpoint(out/f'course.stopped.step{step}.json')
            else:meta['stop_note']='Current weights were not exported; use last_complete_checkpoint at checkpoint_steps.'
        else:
            meta['status']='exporting'
            filename='mixed-'+datetime.now().astimezone().strftime('%Y-%m-%d-%H%M%S')+'-comprehensive-balanced-course.json'
            proof=save_checkpoint(out/filename)
            save_json(out/'completed.json',dict(checkpoint=filename,sha256=proof['sha256'],deployment=False))
            meta.update(status='finished',finished_at=now())
            final_meta=Path(str(out/filename)+'.meta.json')
            payload=json.loads(final_meta.read_text(encoding='utf-8'));payload.update(status='finished',finished_at=meta['finished_at'])
            save_json(final_meta,payload)
    except BaseException as exc:
        meta.update(status='failed',stopped_at=now(),error_type=type(exc).__name__,error=str(exc),
                    unsafe_partial_update=boundary.unsafe,interrupted_phase=boundary.phase)
        raise
    finally:
        for signum,handler in handlers.items():signal.signal(signum,handler)
        meta.update(steps=step,final_loss=lastloss,pool_statistics=stats)
        if queues is not None:
            meta['exposure']=exposure_report(corpora,queues,out,plan=plan)
            meta['actual_replay_accounting']=replay_accounting(corpora,queues,plan)
        save_json(out/'run.meta.json',meta);save_json(out/'pool-statistics.json',stats)
        print('finished_at='+now()+' status='+meta['status'],flush=True)


if __name__=='__main__':main()
