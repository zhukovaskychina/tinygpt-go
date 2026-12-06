"""Read-only historic source; offline existing oracles, never model runtime."""
import hashlib,json,re,sys,time
from pathlib import Path
from collections import Counter
from datetime import datetime
ROOT=Path.cwd();OUT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'scripts'))
from curate_legacy_course import verify_math,verify_size
from prompt_contract import normalize_training_messages
from train_comprehensive_course import encode_dialog,persona_prefix
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
digest=lambda x:hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,x):
 with p.open('x',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
source=Path('D:/workspaces/GolandProjects/tinygpt-go/data/mixed-7m/v1/train.jsonl');source_sha=sha(source)
assert source_sha=='1e71908497e5bd3f88c33c22dcf8d27f42a009434a356067c1003eaf19aea94c'
persona_path=ROOT/'out/units-contract-20m-20261203/reference/persona.json';vocab_path=persona_path.with_name('run1-vocab.json')
assert sha(persona_path)=='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
assert sha(vocab_path)=='07bf6fe8ca7f61f8e84f5ba7531eda053a879194fc7ee6cfa2dce1fe8bea31ab'
prefix=persona_prefix(json.loads(persona_path.read_text(encoding='utf-8-sig')))
vocab=json.loads(vocab_path.read_text(encoding='utf-8-sig'));vocab=vocab.get('vocabulary') if isinstance(vocab,dict) else vocab
class Encoder(dict):
 def __missing__(self,c):self[c]=len(self)+2;return self[c]
encoder=Encoder({c:i+2 for i,c in enumerate(vocab)})
held_path=ROOT/'data/balanced-writing-v1/plan/forbidden_entities.json';held=json.loads(held_path.read_text(encoding='utf8'));assert len(held)==640
forbidden=re.compile('|'.join(map(re.escape,held)));contexts=set();eval_sources=[]
for p in sorted((ROOT/'out/balanced-course-training-20261203/eval-contract-v2').glob('*.generalization.jsonl')):
 for l in p.open(encoding='utf8'):
  r=json.loads(l);ms=normalize_training_messages(r['messages']);contexts.add(digest(ms[:-1]))
 eval_sources.append(dict(path=str(p),sha256=sha(p)))
views=OUT/'legacy-source-views';views.mkdir(exist_ok=False)
handles={k:(views/(k+'.oracle-normalized.candidate.jsonl')).open('x',encoding='utf8') for k in ['math','reasoning']}
counts=Counter();accepted=Counter();errors=Counter();chars=Counter();tokens=Counter();seen={k:set() for k in handles};parents={k:set() for k in handles};facts={k:set() for k in handles};families={k:Counter() for k in handles};start=time.monotonic();started=datetime.now().astimezone().isoformat()
try:
 with source.open('rb') as f:
  for line,raw in enumerate(f,1):
   r=json.loads(raw);cap=r.get('capability');counts[str(cap)]+=1
   if cap not in handles:continue
   try:
    original_sha=digest(r);original_id=r.get('id');ms=normalize_training_messages(r['messages'])
    if forbidden.search(''.join(m['content'] for m in ms)):raise ValueError('held640')
    if digest(ms[:-1]) in contexts:raise ValueError('opened_eval_exact_context_overlap')
    if any(m.get('role')!=('user' if j%2==0 else 'assistant') or not isinstance(m.get('content'),str) or not m['content'].strip() or '\n' in m['content'] or '\r' in m['content'] for j,m in enumerate(ms)):raise ValueError('role_empty_or_multiline')
    key=digest(ms)
    if key in seen[cap]:raise ValueError('exact_normalized_dialogue_duplicate')
    candidate=dict(r,messages=ms)
    evidence=(verify_math if cap=='math' else verify_size)(candidate)
    ids,mask,aux,stops=encode_dialog(candidate,encoder,prefix)
    if len(ids)-1>2048:raise ValueError('context2048')
    parent=str(r.get('source_document_id') or r.get('scene_id') or r.get('scene_group') or r.get('group') or original_id or 'line-'+str(line))
    fact=str(r.get('fact_id') or 'exact-question:'+digest(ms[0]['content']))
    candidate.update(id='legacy-mixed-'+cap+'-'+key,source_document_id='legacy-mixed:'+parent,fact_id=fact,split='train',
     mechanical_derivation=dict(source_path=str(source),source_sha256=source_sha,source_line_one_based=line,source_raw_line_sha256=hashlib.sha256(raw).hexdigest(),source_canonical_row_sha256=original_sha,source_original_id=original_id,normalization='only six literal markers removed from every message; no semantic edit',legacy_origin=True,init_seen_claim=False,oracle=evidence),training_ready=False,deployment=False)
    handles[cap].write(canon(candidate)+'\n');seen[cap].add(key);accepted[cap]+=1;chars[cap]+=sum(len(m['content']) for m in ms);tokens[cap]+=sum(mask)
    parents[cap].add(parent);facts[cap].add(fact);families[cap][str(r.get('category'))]+=1
   except (ValueError,KeyError,TypeError,SyntaxError,ZeroDivisionError) as e:errors[cap+':'+str(e)]+=1
   if line%100000==0:print('scanned='+str(line)+' accepted='+str(dict(accepted))+' elapsed='+str(round(time.monotonic()-start,1)),flush=True)
finally:
 for h in handles.values():h.close()
assert sha(source)==source_sha
report=dict(started_at=started,finished_at=datetime.now().astimezone().isoformat(),source=dict(path=str(source),sha256=source_sha),source_capability_counts=dict(counts),oracle_verified_accepted=dict(accepted),rejections=dict(errors),held640_sha256=sha(held_path),opened_eval_sources=eval_sources,files={k:dict(path=str(views/(k+'.oracle-normalized.candidate.jsonl')),sha256=sha(views/(k+'.oracle-normalized.candidate.jsonl')),rows=accepted[k],message_characters=chars[k],assistant_supervised_tokens=tokens[k],source_parents=len(parents[k]),source_facts=len(facts[k]),category_counts=dict(families[k]),replay_class='old',legacy_origin_evidence='Original historic mixed-7m train file SHA and source original row binding; not init exposure') for k in handles},oracle_code={n:sha(ROOT/'scripts'/n) for n in ['curate_legacy_course.py','validate_rule_expansion.py','prompt_contract.py','train_comprehensive_course.py']},training_ready=False,gates_passed=False,deployment=False,independent_content_audit_performed=False,new_rows_generated=False,formal_selection_made=False,fact_identity_limit='source fact key or exact normalized question; not full rational equivalence dedup')
save(OUT/'legacy-views.report.json',report);print(canon(dict(done=True,accepted=dict(accepted),message_characters=dict(chars),elapsed=time.monotonic()-start)),flush=True)
