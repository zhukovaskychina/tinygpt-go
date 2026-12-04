"""Mechanical candidate source ledger only. No content judge, GPU or model load."""
import hashlib,json,re,sys,time
from pathlib import Path
from collections import Counter
from datetime import datetime
ROOT=Path.cwd();OUT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'scripts'))
from prompt_contract import normalize_training_messages,TASK_LABELS
from train_comprehensive_course import encode_dialog,persona_prefix
from course_content_budget import semantic_messages
from curate_legacy_course import classify,reading_span
from build_poetry_curriculum import oracle as poem_oracle
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
digest=lambda x:hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rr(p):
 with Path(p).open(encoding='utf-8-sig') as f:
  for i,l in enumerate(f,1):
   if l.strip():yield i,json.loads(l)
def save(p,x):
 with p.open('x',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
V=OUT/'mechanical-source-views';V.mkdir(exist_ok=False);bindings=[]
def split_views(source,selectors,changes=None):
 source=Path(source);sh=sha(source);handles={name:(V/(name+'.jsonl')).open('x',encoding='utf8') for name in selectors};ct=Counter()
 try:
  for line,r in rr(source):
   for name,fn in selectors.items():
    if not fn(r):continue
    result=dict(r)
    if changes is not None:result=changes(result)
    result['mechanical_origin_binding']=dict(source_path=str(source),source_sha256=sh,source_line_one_based=line,source_canonical_row_sha256=digest(r),original_id=r.get('id'),init_seen='unknown')
    result['training_ready']=False;result['deployment']=False;handles[name].write(canon(result)+'\n');ct[name]+=1
 finally:
  for h in handles.values():h.close()
 assert sha(source)==sh
 for name in selectors:bindings.append(dict(view=str(V/(name+'.jsonl')),source=str(source),source_sha256=sh,rows=ct[name]))
 return {name:V/(name+'.jsonl') for name in selectors}
# The source_index is a frozen source-file reference, not a capability heuristic.
tool_manifest=json.loads((ROOT/'data/planning-tools-course-v1/tool-contract-v2/manifest.json').read_text())
legacy_tool_sha=next(s['sha256'] for s in tool_manifest['sources'] if s['name']=='legacy-unified')
T=split_views(ROOT/'data/planning-tools-course-v1/tool-contract-v2/train.jsonl',{
 'tools-legacy-origin':lambda r:r['metadata']['contract_correction']['source_file_sha256']==legacy_tool_sha,
 'tools-current-new':lambda r:r['metadata']['contract_correction']['source_file_sha256']!=legacy_tool_sha})
B=split_views(ROOT/'data/legacy-reviewed-course-v1/base-review-v2/review-candidates.jsonl',{
 'legacy-ordinary-dialogue':lambda r:classify(r)=='ordinary_dialogue',
 'legacy-reading-extractive':lambda r:classify(r)=='reading' and reading_span(r),
 'legacy-knowledge':lambda r:classify(r)=='knowledge'})
# Inherit only already-recorded precise holds/correction; no new source interpretation.
holds={};held_evidence=[]
def mark(ids,path,reason):
 for x in ids:holds.setdefault(x,[]).append(dict(path=str(path),sha256=sha(path),reason=reason))
 held_evidence.append(dict(path=str(path),sha256=sha(path)))
p=ROOT/'data/science-independent-reanswer-full-v1/excluded.source-rows.jsonl';mark([r['source_row_id'] for _,r in rr(p) if r['reason']=='missing_input'],p,'previous mechanical missing_input')
p=ROOT/'data/science-review-pilot-v1/independent-review-v2/reviews.actual47.jsonl';mark([r['job_id'].removeprefix('science-reanswer-') for _,r in rr(p) if r['decision']=='quarantine'],p,'known prior exact hold, not re-audited')
p=ROOT/'data/science-independent-reanswer-full-v1/independent-stratified-review-v1/reviews.actual26.jsonl';mark([r['source_row_id'] for _,r in rr(p) if r['quarantine']],p,'known prior exact hold')
p=ROOT/'data/science-independent-reanswer-full-v1/science-full-independent-sample-v1/adjudication-v2/reviews.actual200.jsonl';mark([r['source_row_id'] for _,r in rr(p) if r['independent_decision']!='support'],p,'known prior quarantine/edit-required; no new rewording')
p=ROOT/'data/science-independent-reanswer-full-v1/semantic-risk-hold.pre-reanswer.jsonl';mark([r['source_row_id'] for _,r in rr(p)],p,'previous exact semantic-risk hold; no new review')
p=ROOT/'data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1/current-source-selection.actual100.index-v3.jsonl';index=[r for _,r in rr(p)];mark([r['source_question_id'] for r in index if r['current_decision']=='hold'],p,'known existing hold')
corrections={}
for r in index:
 if r['current_decision']=='accept_answer_correction_content_reviewed':
  desc=r['current_source_version'];path=Path(desc['file']);path=path if str(path).startswith('data') else p.parent/path
  assert sha(path)==desc['file_sha256'];corrected=dict(rr(path))[desc['line']];assert digest(corrected)==desc['canonical_row_sha256'];corrections[r['source_question_id']]=corrected['messages']
def science_change(r):
 if r['id'] in corrections:r['messages']=corrections[r['id']];r['known_answer_correction_inherited']=True
 return r
S=split_views(ROOT/'data/knowledge-course-v4/train.jsonl',{'science-current-known-holds-excluded':lambda r:r['id'] not in holds},science_change)
save(OUT/'known-science-holds-applied.json',dict(known_hold_count=len(holds),holds=holds,existing_answer_corrections=list(corrections),new_content_review=False,source_bytes_unchanged=True))
# Explicit provenance categories. new never means unseen by every historical model.
sources=[]
def add(name,pool,path,cls,role='primary-candidate',oracle='not a deterministic-answer task',**kw):
 sources.append(dict(name=name,pool=pool,path=str(path),replay_class=cls,selection_role=role,oracle_identity=oracle,**kw))
add('math-current600k','math','data/rule-expansion-v1/inventory-v2/math.train.jsonl','new',oracle='frozen validate_rule_expansion independent text/rational/trace oracle; original report inherited')
add('math-core1724','math','data/elementary-core-math-v1/train.jsonl','new',oracle='curate_legacy_course.verify_math supports complete core explanations')
add('reasoning-current600k','reasoning','data/rule-expansion-v1/inventory-v2/reasoning.train.jsonl','new',oracle='frozen validate_rule_expansion text closure/proof-edge oracle; original report inherited')
add('user-state-current-v4','user_state','data/user-state-course-v1/clear-coreference-v4/train.jsonl','new',oracle='frozen validate_user_state_course actual-user latest-state oracle; original report inherited')
add('poetry-complete320','poetry','data/poetry-balanced-course-v1/train.jsonl','new',oracle='source-exact poem oracle rerun; all320 works and1280 recitations; taught memory, not new fact generalization')
add('tools-legacy1024','tools',T['tools-legacy-origin'],'old',oracle='frozen legacy migration independent call/args/result oracle, unified wire/call_id; inherited')
add('tools-new7287','tools',T['tools-current-new'],'new',oracle='frozen selected offline worlds and lossless adapter, actual trace/result oracle; inherited')
add('tools-clock-weather600','tools','data/clock-weather-retention-v1/train.jsonl','new',oracle='validate_clock_weather_retention fixed offline world oracle; not actual current weather/clock')
add('knowledge-character-fields','knowledge','data/legacy-reviewed-course-v1/character-field-review/source-field-verified.jsonl','new',oracle='exact external dictionary fields, source verification inherited; not expert or official grade certification')
add('knowledge-pinyin5006','knowledge','data/pinyin-balanced-candidate-v1/train.candidate.jsonl','new',oracle='frozen independent provided-reading initial/final parser exclusions, not unique-reading claim')
add('knowledge-pinyin-foundation69','knowledge','data/pinyin-foundation-pilot-v1/candidates-v2/train.candidate.jsonl','new',oracle='frozen primary spelling/whole-syllable finite oracle; coverage explicitly limited')
add('knowledge-curated84','knowledge','data/curated-knowledge-v1/train.jsonl','new',oracle='authored fixed facts; no new semantic audit')
add('knowledge-science-known-current','knowledge',S['science-current-known-holds-excluded'],'new',oracle='existing direct source answers minus known holds and one approved correction; no new teacher reason target or semantic approval')
add('knowledge-legacy189','knowledge',B['legacy-knowledge'],'old',oracle='historical direct source; no new semantic audit',origin_evidence='base-review-v2 binds elementary v3 historic broad source')
add('dialogue-legacy-existing','dialogue',B['legacy-ordinary-dialogue'],'old',known_classification='existing curate_legacy_course.classify, math_followup/refusal/persona excluded; not new semantic certification')
add('dialogue-Belle-prior-train2990','dialogue','data/belle-dialogue/v2/selected/train.jsonl','old',origin_evidence='project preexisting selected train artifact with manifest; GPL3 research only; no prior dev/holdout read')
add('dialogue-Belle-new-pages2988','dialogue','data/course-expansion-sources-v1/belle-viewer-snapshot-v1/partial76-initial-scan-v2/dialogue_review.candidate.jsonl','new',known_classification='frozen scanner dialogue bucket only; math57/knowledge242 not mixed into chat; GPL3 research only; incomplete76-page source')
for name,path in [
 ('dialogue-stepwise-pilot','data/stepwise-dialogue-course-v1/pilot-v1/content-review-v2/semantic-reviewed.candidates.jsonl'),
 ('dialogue-stepwise40','data/stepwise-dialogue-course-v1/batch2-v1/content-review-v1/semantic-reviewed.candidates.jsonl'),
 ('dialogue-stepwise200','data/stepwise-dialogue-course-v1/batch3-v2/content-review-v2/semantic-reviewed.candidates.jsonl'),
 ('dialogue-natural16','data/stepwise-dialogue-course-v1/natural-everyday16-v1/current16-content-reviewed-candidate-v1/dialogues.actual16.content-reviewed.candidate.jsonl'),
 ('dialogue-natural32-current31','data/stepwise-dialogue-course-v1/natural-everyday32-batch2-v1/current32-content-and-selected31-adapter-v1/selected31.single-paragraph-dialogues.jsonl')]:add(name,'dialogue',path,'new',origin_evidence='new current teacher actual/explicit edited targets; identities preserved, not student scores')
add('reading-current42','reading','data/reading-reviewed-prose-v1/pilot24-frozen-v1/current42-content-reviewed-v1/reading.actual42.content-reviewed.jsonl','new',oracle='literal evidence mechanical binding and historical exact QA decisions only; no new audit')
add('reading-legacy-extractive3000','reading',B['legacy-reading-extractive'],'old',role='optional-existing-source',oracle='existing reading_span verifies answer substring; general-domain/no official primary grade claim')
add('cot-legacy-source68533','cot','D:/workspaces/GolandProjects/tinygpt-go/data/cot-7m/v1/train.jsonl','old',oracle='original full proof protocol retained; no full existing independent trace oracle located, do not certify all steps by final value',oracle_gap=True)
legacy=json.loads((OUT/'legacy-views.report.json').read_text())
for k,v in legacy['files'].items():add('legacy-mixed-oracle-'+k,k,v['path'],'old',role='optional-oracle-verified-stock',oracle='existing independent text oracle rerun on every admitted row; see legacy-views.report.json')
save(OUT/'source-descriptors.candidate.json',dict(sources=sources,view_bindings=bindings,essay_owner='legacy_review; this task does not write its ledger',training_mode='fixed-pool-mean-v2',gates_passed=False,training_ready=False,deployment=False,content_policy='teacher-distilled-not-independently-content-audited; prior exact evidence optional',no_formal_steps_chosen=True,legacy_origin_not_six_capability_replay_coverage=True,init_seen='unknown',legacy_origin_40_percent_is_not_a_gate=True))
# All sources are scanned, without loading a teacher or student checkpoint.
persona_path=ROOT/'out/units-contract-20m-20261203/reference/persona.json';vocab_path=persona_path.with_name('run1-vocab.json')
assert sha(persona_path)=='14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51';assert sha(vocab_path)=='07bf6fe8ca7f61f8e84f5ba7531eda053a879194fc7ee6cfa2dce1fe8bea31ab'
prefix=persona_prefix(json.loads(persona_path.read_text(encoding='utf-8-sig')));vocab=json.loads(vocab_path.read_text(encoding='utf-8-sig'));vocab=vocab['vocabulary'] if isinstance(vocab,dict) else vocab
class Encoder(dict):
 def __missing__(self,c):self[c]=len(self)+2;return self[c]
encoder=Encoder({c:i+2 for i,c in enumerate(vocab)});old_vocab=set(vocab)
held_path=ROOT/'data/balanced-writing-v1/plan/forbidden_entities.json';held=json.loads(held_path.read_text(encoding='utf8'));assert len(held)==640
forbidden=re.compile('|'.join(map(re.escape,held)));profiles=[];global_messages={};poems={r['poem_id']:r for _,r in rr(ROOT/'data/poetry-balanced-course-v1/poems.jsonl')};start=time.monotonic()
for desc in sources:
 p=Path(desc['path']);before=sha(p);count=0;char=semantic=supervised=valid=unique_semantic_chars=0;turns=Counter();categories=Counter();split=Counter();fail=Counter();parents=Counter();facts=Counter();keys=Counter();seen=set();sseen=set();all_newchars=set();maxlen=0;crossdup=Counter();newlines=0;source_markers=0
 for line,r in rr(p):
  count+=1;messages=r.get('messages',[]);rawchars=sum(len(m.get('content','')) for m in messages);char+=rawchars;turns[len(messages)//2]+=1;categories[str(r.get('category') or r.get('family') or r.get('source'))]+=1;split[str(r.get('split','unspecified'))]+=1
  source_markers+=sum(m.get('content','').count(t) for m in messages for t in TASK_LABELS)
  try:
   ms=normalize_training_messages(messages)
   if desc['pool']=='dialogue':
    oldkind=classify(dict(r,capability='chat',messages=ms))
    if oldkind in ('math_followup','refusal_specialist','persona_identity','essay','tools'):raise ValueError('known_nonordinary_class:'+oldkind)
   if forbidden.search(''.join(m['content'] for m in ms)):raise ValueError('held640')
   normalized=dict(r,messages=ms)
   actual=semantic_messages(normalized);nsemantic=sum(len(m['content']) for m in actual);semantic+=nsemantic
   semkey=digest([(m['role'],m['content']) for m in actual])
   if semkey not in sseen:sseen.add(semkey);unique_semantic_chars+=nsemantic
   ids,mask,aux,stops=encode_dialog(normalized,encoder,prefix)
   if len(ids)-1>2048:raise ValueError('context2048')
   maxlen=max(maxlen,len(ids)-1);supervised+=sum(mask)
   for m in ms:all_newchars.update(set(m['content'])-old_vocab)
   if desc['pool']=='poetry' and ms[-1]['content']!=poem_oracle(poems[r['poem_id']],r['oracle']):raise ValueError('poem_source_oracle')
   key=digest(ms)
   if key in seen:raise ValueError('duplicate_normalized_messages_within_source')
   seen.add(key)
   if key in global_messages:crossdup[global_messages[key]]+=1
   else:global_messages[key]=desc['name']
   parent_key=next((k for k in ['source_document_id','parent_document_id','original_work_id','document_id','poem_id','scene_id','scene_group','group'] if r.get(k) is not None),None)
   fact_key=next((k for k in ['fact_id','fact_scene','learning_objective_id','core_fact'] if r.get(k) is not None),None)
   parent=str(r[parent_key]) if parent_key else desc['name']+':source-line:'+str(line)
   fact=str(r[fact_key]) if fact_key else 'exact-question:'+digest(ms[0]['content'])
   parents[parent]+=1;facts[fact]+=1;keys['parent:'+str(parent_key or 'source_line_fallback')]+=1;keys['fact:'+str(fact_key or 'exact_question_fallback')]+=1;valid+=1
  except (ValueError,KeyError,TypeError,IndexError) as e:fail[str(e)]+=1
  if count%100000==0:print('inventory='+desc['name']+' rows='+str(count)+' elapsed='+str(round(time.monotonic()-start,1)),flush=True)
 assert sha(p)==before
 result=dict(desc,sha256=before,bytes=p.stat().st_size,actual_rows=count,message_content_characters=char,semantic_content_characters_excluding_tool_schema_results_transport=semantic,deduplicated_complete_semantic_row_characters=unique_semantic_chars,assistant_supervised_tokens_including_newline_final_eos=supervised,mechanically_admissible_rows=valid,mechanical_rejections=dict(fail),source_markers_removed_count=source_markers,max_prospective_encoded_input_tokens=maxlen,old_vocab_oov_character_types=len(all_newchars),turn_distribution=dict(turns),source_split_distribution=dict(split),category_distribution=dict(categories),source_parent_keys=dict(keys),declared_source_parents=len(parents),declared_facts_or_question_fallback=len(facts),parent_task_count_histogram=dict(Counter(parents.values())),fact_task_count_histogram=dict(Counter(facts.values())),exact_duplicate_rows_against_prior_sources=dict(crossdup),formal_training_ready=False,content_quality_certified=False,student_migration_performed=False,student_capability_tested=False,init_seen='unknown')
 profiles.append(result);save(OUT/(desc['name']+'.profile.json'),result);print('finished_source='+desc['name']+' rows='+str(count)+' admissible='+str(valid),flush=True)
save(OUT/'inventory.actual-sources.json',dict(finished_at=datetime.now().astimezone().isoformat(),sources=profiles,prospective_vocab_characters=len(encoder),old_vocab_characters=len(vocab),context=2048,persona_sha256=sha(persona_path),old_vocab_sha256=sha(vocab_path),held640_sha256=sha(held_path),all_rows_actually_streamed=True,no_semantic_reviews_or_teacher_judge=True,gates_passed=False,training_ready=False,deployment=False))
save(OUT/'prospective-vocabulary.inventory-only.json',''.join(c for c,i in sorted(encoder.items(),key=lambda t:t[1])))
print('done inventory sources='+str(len(profiles)),flush=True)
