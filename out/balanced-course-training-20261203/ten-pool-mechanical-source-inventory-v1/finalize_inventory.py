"""Final mechanical table; no new model or semantic review."""
import array,hashlib,json,re,sys
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
ROOT=Path.cwd();OUT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'scripts'))
from prompt_contract import normalize_training_messages
from train_comprehensive_course import POOL_WEIGHTS
from course_content_budget import student_budget
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rr(p):
 with Path(p).open(encoding='utf-8-sig') as f:
  for i,l in enumerate(f,1):
   if l.strip():yield i,json.loads(l)
def save(p,x):
 with p.open('x',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
inv=json.loads((OUT/'inventory.actual-sources.json').read_text());profiles={r['name']:r for r in inv['sources']};views=OUT/'selection-indexes';views.mkdir(exist_ok=False)
held=json.loads((ROOT/'data/balanced-writing-v1/plan/forbidden_entities.json').read_text());pat=re.compile('|'.join(map(re.escape,held)))
# Deterministic admitted-line map. The source bytes are never rewritten.
state=profiles['user-state-current-v4'];accepted=array.array('I');reject=[]
for i,r in rr(state['path']):
 hits=sorted(set(pat.findall(''.join(m['content'] for m in r['messages']))))
 if hits:reject.append(dict(line_one_based=i,id=r['id'],canonical_row_sha256=digest(r),held_matches=hits))
 else:accepted.append(i)
assert len(accepted)==147359 and len(reject)==2641
(views/'state.admissible-lines.u32').write_bytes(accepted.tobytes());save(views/'state.held640-exclusions.json',dict(source_path=state['path'],source_sha256=state['sha256'],row_count=state['actual_rows'],admitted=len(accepted),excluded=reject,line_index_byteorder=sys.byteorder,new_content_audit=False))
# Dedup old Belle against the earlier explicit legacy ordinary source.
prior=profiles['dialogue-legacy-existing'];seen={digest(normalize_training_messages(r['messages'])) for _,r in rr(prior['path'])};old=profiles['dialogue-Belle-prior-train2990'];keep=array.array('I');dups=[]
for i,r in rr(old['path']):
 h=digest(normalize_training_messages(r['messages']))
 if h in seen:dups.append(dict(line_one_based=i,id=r['id'],messages_sha256=h))
 else:keep.append(i);seen.add(h)
assert len(keep)==797 and len(dups)==2193
(views/'old-Belle.extra797-lines.u32').write_bytes(keep.tobytes());save(views/'old-Belle.exact-crosssource-duplicates.json',dict(source_sha256=old['sha256'],prior_source_sha256=prior['sha256'],duplicates=dups,extra_rows=len(keep),line_index_byteorder=sys.byteorder))
# Reuse existing coarse CATEGORY metadata only, not its accept/quarantine verdicts.
review_path=ROOT/'data/course-expansion-sources-v1/belle-viewer-snapshot-v1/independent150-v1/adjudication-v3-final/reviews.actual150.jsonl';reviews={r['source_record']['id']:r for _,r in rr(review_path)}
new=profiles['dialogue-Belle-new-pages2988'];scope_counts=Counter();indices=defaultdict(lambda:array.array('I'));bindings=[]
for i,r in rr(new['path']):
 prior=reviews.get(r['id'])
 if prior:
  assert digest(r['messages'])==digest(prior['source_record']['messages'])
  scope=prior['actual_scope_coarse'];bindings.append(dict(id=r['id'],line_one_based=i,scope=scope,source_row_sha256=digest(r),existing_review_record_sha256=digest(prior)))
 else:scope='scanner_broad_dialogue_not_finely_classified'
 scope_counts[scope]+=1;indices[scope].append(i)
for scope,a in indices.items():(views/('new-Belle.'+scope+'.lines.u32')).write_bytes(a.tobytes())
assert scope_counts['ordinary_natural_exchange']==16 and scope_counts['scanner_broad_dialogue_not_finely_classified']==2838
save(views/'new-Belle.existing-scope-bindings.json',dict(source_path=new['path'],source_sha256=new['sha256'],classification_file=str(review_path),classification_file_sha256=sha(review_path),scope_counts=dict(scope_counts),rows=bindings,not_using_old_quality_verdict_as_new_gate=True,no_new_content_review=True,line_index_byteorder=sys.byteorder))
# Exact currently LF-bearing scenes are a FORMAT todo, without silently flattening.
natural=profiles['dialogue-natural16'];lf=[];no_lf=array.array('I')
for i,r in rr(natural['path']):
 if any('\n' in m['content'] or '\r' in m['content'] for m in r['messages']):lf.append(dict(line_one_based=i,id=r['id'],messages_sha256=digest(r['messages'])))
 else:no_lf.append(i)
(views/'natural16.single-paragraph13-lines.u32').write_bytes(no_lf.tobytes());save(views/'natural16.explicit-LF-adapter-pending.json',dict(source_sha256=natural['sha256'],pending_rows=lf,no_raw_messages_changed=True,no_format_pass_claim_for_these3=True))
# Stable source paths/SHA plus admission indices, not a prematurely runnable recipe.
source_rows=[]
for r in inv['sources']:
 item=dict(name=r['name'],pool=r['pool'],path=r['path'],sha256=r['sha256'],replay_class=r['replay_class'],actual_file_rows=r['actual_rows'],mechanical_candidate_rows=r['mechanically_admissible_rows'],role=r['selection_role'],oracle_identity=r['oracle_identity'],source_profile_path=str(OUT/(r['name']+'.profile.json')),source_profile_sha256=sha(OUT/(r['name']+'.profile.json')))
 if r['name']=='user-state-current-v4':item.update(admission_line_index=str(views/'state.admissible-lines.u32'),filtered_materialization_required=True)
 if r['name']=='dialogue-Belle-prior-train2990':item.update(mechanical_candidate_rows=797,admission_line_index=str(views/'old-Belle.extra797-lines.u32'),filtered_materialization_required=True)
 if r['name']=='dialogue-Belle-new-pages2988':item.update(mechanical_candidate_rows=16,admission_line_index=str(views/'new-Belle.ordinary_natural_exchange.lines.u32'),filtered_materialization_required=True,additional_broad_candidates=2838,known_nonordinary_by_prior_classification=134,not_a_new_semantic_gate=True)
 if r['name']=='dialogue-natural16':item.update(admission_line_index=str(views/'natural16.single-paragraph13-lines.u32'),filtered_materialization_required=True,explicit_LF_format_pending=3)
 source_rows.append(item)
# Known parent/fact field choices remain metadata; NONE are injected in prompts.
fields={
 'math-current600k':('scene_id','scene_id'),'reasoning-current600k':('scene_id','scene_id'),'math-core1724':('core_fact','core_fact'),
 'user-state-current-v4':('scene_id','scene_id'),'poetry-complete320':('source_document_id','fact_id'),
 'knowledge-character-fields':('character','id'),'knowledge-pinyin5006':('character','fact_id'),'knowledge-pinyin-foundation69':('source_character_audit_only','fact_id'),
 'knowledge-curated84':('document_id','id'),'knowledge-science-known-current':('document_id','document_id'),'knowledge-legacy189':('id','id'),
 'dialogue-legacy-existing':('id','id'),'dialogue-Belle-prior-train2990':('id','conversation_group'),'dialogue-Belle-new-pages2988':('source_document_id','fact_id'),
 'reading-current42':('parent_document_id','id'),'reading-legacy-extractive3000':('source_context_sha256','source_qa_id')}
for item in source_rows:
 key=item['name']
 if key in fields:item.update(origin_field=fields[key][0],fact_field=fields[key][1])
 elif key.startswith('tools-'):item.update(origin_field='source_document_id',fact_field='fact_id')
 elif key.startswith('legacy-mixed-'):item.update(origin_field='source_document_id',fact_field='fact_id')
 elif key.startswith('dialogue-stepwise-'):item.update(origin_field='source_document_id',fact_field='fact_id',source_opened_split_retention_identity=True)
 elif key.startswith('dialogue-natural'):item.update(origin_field='source_document_id',fact_field='id',source_opened_split_retention_identity=True)
 elif key=='cot-legacy-source68533':item.update(origin_field=None,fact_field=None,mechanical_binding_derivation_required='No row ID/parent/fact fields in original. Bind source-file SHA+line+exact question hash, retain full proof; no semantic edits.',independent_full_trace_oracle_gap=True)
 pools={k:[] for k in POOL_WEIGHTS}
for item in source_rows:pools[item['pool']].append(item)
pools['essay']=dict(owner='legacy_review',sources_pending=True,baseline_parent_count_from_root=4214,remaining_generation_target_from_root=1786,old1939_new_views_owned_elsewhere=True)
# Two inventory-only views, not formal S choices. Optional legacy stocks remain optional.
def composition(include_optional=False,broad=False):
 result={k:dict(old=0,new=0,unknown=0) for k in POOL_WEIGHTS if k!='essay'}
 for s in source_rows:
  if s['role']!='primary-candidate' and not include_optional:continue
  result[s['pool']][s['replay_class']]+=s['mechanical_candidate_rows']
 if broad:result['dialogue']['new']+=2838
 return result
compositions={name:composition(optional,broad) for name,optional,broad in [('current_classified_primary',False,False),('primary_plus_broad_scanner_stock',False,True),('all_optional_legacy_stock',True,False)]}
feasible={}
for name,rows_by_pool in compositions.items():
 ceiling=min(sum(v.values()) for v in rows_by_pool.values());stats=[]
 for steps in range(1,ceiling+1):
  masslo=masshi=0.;per={}
  for k,v in rows_by_pool.items():
   n=sum(v.values());b=(n+steps-1)//steps;visits=steps*b;extra=visits-n;old=v['old'];nonold=n-old
   low=old+max(0,extra-nonold);high=old+min(extra,old)
   lo=POOL_WEIGHTS[k]*low/visits;hi=POOL_WEIGHTS[k]*high/visits;masslo+=lo;masshi+=hi
   per[k]=dict(rows=n,old_source_rows=old,new_source_rows=v['new'],batch_per_update=b,visits=visits,second_pass_rows=extra,epochs=visits/n,old_weighted_share_lower=lo,old_weighted_share_upper=hi)
  stats.append(dict(steps=steps,known_9pool_old_weighted_share_lower=masslo,known_9pool_old_weighted_share_upper=masshi,overall_including_unknown_essay_lower=masslo,overall_including_unknown_essay_upper=masshi+.20,pools=per))
 feasible[name]=dict(inventory_rows=rows_by_pool,steps_range_before_essay_owner_binding=[1,ceiling],old9_weighted_share_range=[min(s['known_9pool_old_weighted_share_lower'] for s in stats),max(s['known_9pool_old_weighted_share_upper'] for s in stats)],overall_old_weighted_range_with_essay_unbound=[min(s['known_9pool_old_weighted_share_lower'] for s in stats),max(s['known_9pool_old_weighted_share_upper'] for s in stats)+.20],all_steps=stats)
 save(OUT/(name+'.finite-source-weight-intervals.json'),feasible[name])
shortfalls={}
for n in [100,500,1500]:
 shortfalls[str(n)]={k:max(0,n-sum(v.values())) for k,v in compositions['current_classified_primary'].items() if k in ('dialogue','reading','knowledge','cot')}
model_preview=student_budget(dict(dim=384,layers=9,heads=12,gelu=True,context=2048,vocab_size=inv['prospective_vocab_characters']+2))
report=dict(finished_at=datetime.now().astimezone().isoformat(),source_count=len(source_rows),essay_external_owner=True,source_table=source_rows,current_classified_inventory=compositions['current_classified_primary'],scenarios={k:{x:y for x,y in v.items() if x!='all_steps'} for k,v in feasible.items()},
 quantity_shortfall_at_illustrative_S_not_formal_selection=shortfalls,other_cot_scope='68533 legacy full proofs exist, source/format mechanically valid; full independent trace oracle gap, mostly math/transitive/bAbI, not claimed broad everyday deliberation.',
 held_state=dict(raw=150000,held640_matches=2641,admissible=147359),chat=dict(legacy_sources_after_exact_crosssource_dedup=3536,known_new_ordinary_or_current_teacher=291,new_Belle_known_ordinary=16,broad_new_Belle_not_finely_classified=2838,known_nonordinary_new_Belle=134,new_content_reviews=0),
 source_origin_share_not_old_skill_replay_coverage=True,legacy_origin_40percent_is_not_a_gate=True,init_seen='unknown',new_char_vocab_scope='append-only prospective char cost only; not actual student migration; final joint essay vocabulary/encoder must be rechecked',student_model_budget_preview=model_preview,
 semantic_count_scope_note='raw message chars count all source rows. Profile semantic char counts normalize then exclude held/known classifier failures before codec; includes a later codec-rejected prefix. They are diagnostic, not final packer gate. Complete semantic-row/global dedup/student parameter gates remain final packer responsibilities.',
 gates_passed=False,training_ready=False,deployment=False,no_formal_S_chosen=True,no_student_or_teacher_started=True,no_new_semantic_or_teacher_judge=True)
save(OUT/'inputs.candidate.json',dict(schema='ten-pool-mechanical-source-options-v1',training_mode='fixed-pool-mean-v2',pools=pools,persona=dict(path=str(ROOT/'out/units-contract-20m-20261203/reference/persona.json'),sha256=inv['persona_sha256']),vocab=dict(path=str(ROOT/'out/units-contract-20m-20261203/reference/run1-vocab.json'),sha256=inv['old_vocab_sha256']),student_init=None,steps=None,not_directly_executable='essay owner/source-line materialization/source split/actual student init must be frozen by root; this is an inventory, not selected recipe',gates_passed=False,training_ready=False,deployment=False))
save(OUT/'summary.json',report)
save(OUT/'artifact-sha256.json',{str(f.relative_to(OUT)):sha(f) for f in sorted(OUT.rglob('*')) if f.is_file()})
print(canon(dict(inputs_sha256=sha(OUT/'inputs.candidate.json'),summary_sha256=sha(OUT/'summary.json'),current=compositions['current_classified_primary'],shortfalls=shortfalls,scenarios=report['scenarios'])))
