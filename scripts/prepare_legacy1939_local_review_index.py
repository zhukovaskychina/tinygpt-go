"""Local-only exact provenance/status index for the actual old1939 selection.

Not semantic review of unread rows, not jobs, not an upload package or train list.
Frozen originals and prior receipts are read-only. Every output refuses overwrite.
"""
import hashlib,json,re
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
from prepare_bnu8119_inventory import normalize,privacy_candidates,PRIMARY,PRIMARY_SHA,OLD,OLD_SHA,MAP,MAP_SHA,FORBIDDEN,FORBIDDEN_SHA

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'data/balanced-writing-v1'
OUT=BASE/'legacy1939-local-review-index-v1'
LABELS=tuple('【'+s+'】' for s in ('对话','作文','解题','推理','工具','推导'))
def sha(v):return hashlib.sha256(v if isinstance(v,bytes) else v.encode()).hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def objsha(v):return sha(canon(v))
CACHE={};INPUTS={}
def read(p,expected=None):
 p=Path(p).resolve()
 if p not in CACHE:
  raw=p.read_bytes();h=sha(raw)
  if expected is not None:assert h==expected,(str(p),'source hash mismatch')
  rr=list(map(json.loads,raw.decode('utf-8').splitlines()));assert sha(p.read_bytes())==h
  CACHE[p]=(h,rr);INPUTS[str(p)]={'sha256':h,'rows':len(rr)}
 h,rr=CACHE[p]
 if expected is not None:assert h==expected
 return rr
def reference(p,line,row,scope):
 return {'file':str(Path(p).resolve().relative_to(ROOT)),'file_sha256':CACHE[Path(p).resolve()][0],'line':line,'row_canonical_sha256':objsha(row),'scope':scope}
def resolve(p):
 p=Path(p);return p if p.is_absolute() else ROOT/p

def build():
 if OUT.exists():raise FileExistsError('refuse overwrite '+str(OUT))
 old=read(OLD,OLD_SHA);mapping=read(MAP,MAP_SHA);bnu=read(PRIMARY,PRIMARY_SHA)
 assert len(old)==len(mapping)==1939 and len(bnu)==8119
 by_id={r['document_id']:r for r in old};gm={r['legacy_id']:r for r in mapping}
 assert len(by_id)==1939 and set(by_id)==set(gm)
 assert {r['source_kind'] for r in old}=={'legacy-student-research'}
 source_paths={r['source_path'] for r in old};assert len(source_paths)==1
 train=Path(next(iter(source_paths)));expected={r['source_file_sha256'] for r in old};assert len(expected)==1
 train_expected=next(iter(expected));source_lines={r['source_line']:r for r in old};assert len(source_lines)==1939
 # Reproduce the owning extraction: every writing row from this exact file.
 actual={};fullhash=hashlib.sha256();writing_count=0
 with train.open('rb') as f:
  for line_no,raw in enumerate(f,1):
   fullhash.update(raw);row=json.loads(raw)
   if row.get('subject')=='writing':writing_count+=1
   if line_no in source_lines:
    original=source_lines[line_no];assert row==original['original_row'];assert objsha(row)==original['source_row_sha256']
    assert [m['role'] for m in row['messages']]==['user','assistant'];body=row['messages'][1]['content']
    assert body==original['original_body'] and sha(body)==original['original_body_sha256']
    actual[line_no]={'raw_jsonl_line_without_newline_sha256':sha(raw.rstrip(b'\r\n')),'canonical_row_sha256':objsha(row),'historical_user_marker_hits':[s for s in LABELS if s in row['messages'][0]['content']]}
   if line_no%100000==0:print('legacy_train_scan_lines='+str(line_no),flush=True)
 assert fullhash.hexdigest()==train_expected and writing_count==len(actual)==1939
 INPUTS[str(train)]={'sha256':train_expected,'writing_rows':writing_count,'all_lines_scanned':line_no}
 forbidden=json.loads(FORBIDDEN.read_text(encoding='utf-8'));assert sha(FORBIDDEN.read_bytes())==FORBIDDEN_SHA and len(set(forbidden))==640
 INPUTS[str(FORBIDDEN)]={'sha256':FORBIDDEN_SHA,'names':640}
 name_re=re.compile('|'.join(map(re.escape,sorted(forbidden,key=lambda n:(-len(n),n)))))
 current=defaultdict(list);editor_candidates={};root_approvals={};pilot=defaultdict(list);derivative=defaultdict(list)
 roots=[BASE/'legacy-lines011-110-local-editor-v1',BASE/'legacy-lines111-200-local-editor-v1',BASE/'legacy-lines001-010-local-editor-v1']
 prefixes=[['first20','lines031-050','lines051-070','lines071-090','lines091-110'],['lines111-130','lines131-150','lines151-170','lines171-190','lines191-200'],['lines001-010']]
 for folder,pp in zip(roots,prefixes):
  for prefix in pp:
   p=folder/(prefix+'.reviews.local-only.jsonl')
   for i,r in enumerate(read(p),1):
    did=r['parent_document_id'];o=by_id[did];assert r['original_body']==o['original_body'] and r['extracted_body_sha256']==o['original_body_sha256']
    ref=reference(p,i,r,'current_local_full_original_read_and_faithful_copyedit_or_isolation_judgment')
    current[did].append({**ref,'decision':r['decision'],'reviewer':r['reviewer_editor'],'independent_edit_approval':False,'source_upload_line':r['upload_source_line_one_based']})
   p=folder/(prefix+'.candidates.local-only.jsonl')
   for i,r in enumerate(read(p),1):
    did=r['parent_document_id'];assert r['original_body_sha256']==by_id[did]['original_body_sha256'];assert sha(r['body_raw'])==r['body_raw_sha256']
    editor_candidates[did]={**reference(p,i,r,'local_editor_candidate_not_independently_approved'),'body_sha256':r['body_raw_sha256'],'original_body_sha256':r['original_body_sha256']}
 for folder,fn in [(roots[0],'first20.followup2-v2.candidates.local-only.jsonl'),(roots[0],'remaining80.followup4-v2.candidates.local-only.jsonl'),(roots[1],'followup8-v2.candidates.local-only.jsonl')]:
  p=folder/fn
  for i,r in enumerate(read(p),1):
   did=r['parent_document_id'];assert r['original_body_sha256']==by_id[did]['original_body_sha256'] and sha(r['body_raw'])==r['body_raw_sha256']
   editor_candidates[did]={**reference(p,i,r,'preferred_editor_followup_not_independently_approved'),'body_sha256':r['body_raw_sha256'],'original_body_sha256':r['original_body_sha256']}
 assert len(current)==200 and all(len(rr)==1 for rr in current.values()) and len(editor_candidates)==143
 root_index=roots[0]/'current70-local-copyedit-approved-index-v1/parents.actual70.local-only.jsonl'
 for i,r in enumerate(read(root_index,'004a4db978c09299ea9cd004a5dfe1c51ec7b221e705c26636d869ecaf92cc30'),1):
  did=r['parent_document_id'];p=resolve(r['selected_file']);rr=read(p,r['selected_file_sha256']);c=rr[r['selected_line']-1]
  assert c['parent_document_id']==did and c['body_raw_sha256']==r['body_raw_sha256'] and sha(c['body_raw'])==r['body_raw_sha256']
  assert c['original_body_sha256']==by_id[did]['original_body_sha256']
  ap=resolve(r['faithful_copyedit_approval_file']);ar=read(ap,r['faithful_copyedit_approval_sha256'])[r['approval_line']-1];assert objsha(ar)==r['approval_row_canonical_sha256']
  root_approvals[did]={**reference(root_index,i,r,'non_editor_faithful_copyedit_approval_only'),'approval_scope':r['approval_scope'],'body_sha256':r['body_raw_sha256'],'course_final_approval':False}
  editor_candidates[did]={**reference(p,r['selected_line'],c,'current_root_approved_faithful_copyedit_version'),'body_sha256':r['body_raw_sha256'],'original_body_sha256':c['original_body_sha256']}
 assert len(root_approvals)==70
 p=BASE/'legacy-body-pilot-v1/independent-source-review-v1/reviews.local-only.jsonl';pilot_src=BASE/'legacy-body-pilot-v1/frozen/sources.local-only.jsonl';pilot_sources={r['legacy_id']:r for r in read(pilot_src)}
 for i,r in enumerate(read(p,'13352c5406298e59db35bb2ca7798b94ee3c9bb0f03cc078bae67c4e902c0f86'),1):
  did=r['original_work_id'];o=by_id[did];assert sha(r['source_original_body'])==r['source_body_sha256'];assert did not in current
  ref={**reference(p,i,r,'historic_full_source_AI_review'),'reviewer':r['reviewer'],'reviewed_body_sha256':r['source_body_sha256'],'prior_source_light_edit_feasibility':r['source_light_edit_feasibility'],'not_current_candidate_approval':True}
  if r['source_original_body']==o['original_body'] and r['source_body_sha256']==o['original_body_sha256']:pilot[did].append(ref)
  else:
   s=pilot_sources[did];assert s['original_legacy_body']==o['original_body'];assert s['teacher_body']==r['source_original_body'] and s['teacher_body_sha256']==r['source_body_sha256']
   w=s['original_legacy_body']
   for op in s['deidentification']:w=w.replace(op['before'],op['after'])
   assert w==s['teacher_body']
   derivative[did].append({**ref,'scope':'historic_full_review_of_deidentified_derivative_only','original_body_sha256':o['original_body_sha256'],'deidentified_body_sha256':s['teacher_body_sha256'],'provenance_source_file':str(pilot_src.relative_to(ROOT)),'provenance_source_file_sha256':CACHE[pilot_src.resolve()][0],'verified_name_redaction_operations':len(s['deidentification']),'not_exact_original_fulltext_review':True})
 assert len(pilot)==16 and len(derivative)==4
 # Old first10 diagnostics overlap the current200, not ten additional parents.
 p=ROOT/'out/balanced-course-training-20261203/legacy-plain200-v4-first10-independent-v1/reviews.actual10.local-only.jsonl';diagnostics=defaultdict(list)
 for i,r in enumerate(read(p,'52a31b661b83c19ca2d5c17b1d9c6205f97519321e1b9fe46e88141111b8ef4f'),1):
  did=r['legacy_id'];assert did in current and r['original_source_body']==by_id[did]['original_body'] and r['original_source_body_sha256']==by_id[did]['original_body_sha256']
  diagnostics[did].append(reference(p,i,r,'prior_first10_original_and_actual_teacher_output_review; not current_editor_approval'))
 # 120: preserve explicit semantic hold even though a faithful copyedit exists.
 err=roots[1]/'source120-internal-state-review-erratum.local-only.json';errdata=json.loads(err.read_text(encoding='utf-8'));INPUTS[str(err)]={'sha256':sha(err.read_bytes()),'records':1}
 rows=[]
 for ordinal,o in enumerate(old):
  did=o['document_id'];body=o['original_body'];assert sha(body)==o['original_body_sha256'];m=gm[did];assert m['legacy_body_sha256']==sha(body)
  matches=[]
  for idx in m['bnu_raw_indices']:
   b=bnu[idx];normalized,removed,ambiguous=normalize(b['content']);assert normalized==body
   assert not m['grade_verified_from_source'] or b['grade']==m['source_grade']
   matches.append({'raw_index_zero_based':idx,'raw_line_one_based':idx+1,'raw_row_canonical_sha256':objsha(b),'raw_body_sha256':sha(b['content']),'raw_title_sha256':sha(b['title']),'source_grade':b['grade'],'preexisting_footer_removed_for_match':removed,'ambiguous_footer_flag':ambiguous})
  assert matches
  flags=privacy_candidates(body,matches[0]['raw_index_zero_based']);names=sorted(set(name_re.findall(body)));exact=current.get(did,[])+pilot.get(did,[])
  rows.append({'legacy_id':did,'old1939_ordinal_zero_based':ordinal,'old1939_ledger':str(OLD.relative_to(ROOT)),'old1939_ledger_sha256':OLD_SHA,'old1939_ledger_line':ordinal+1,'old1939_ledger_row_canonical_sha256':objsha(o),'original_body_sha256':sha(body),'body_characters':len(body),'source_path_local_only':str(train),'source_file_sha256':train_expected,'source_line_one_based':o['source_line'],'source_row_canonical_sha256':o['source_row_sha256'],**actual[o['source_line']],'source_kind':o['source_kind'],'grade_map_file':str(MAP.relative_to(ROOT)),'grade_map_sha256':MAP_SHA,'source_grade':m['source_grade'],'grade_verified_from_source':m['grade_verified_from_source'],'bnu_primary_local_only':str(PRIMARY),'bnu_primary_sha256':PRIMARY_SHA,'bnu_matching_raw_sources':matches,'exact_original_fulltext_AI_review_evidence':exact,'exact_original_fulltext_review_found':bool(exact),'current_local_copyedit_judgment_complete':did in current,'current_local_editor_candidate':editor_candidates.get(did),'non_editor_copyedit_approval':root_approvals.get(did),'historic_deidentified_derivative_review_only':derivative.get(did,[]),'prior_first10_diagnostic_evidence':diagnostics.get(did,[]),'source_semantic_hold_erratum':{'file':str(err.relative_to(ROOT)),'sha256':sha(err.read_bytes()),'reason':'prior_given_trip_vs_first_human_visit_internal_state_hold'} if did==errdata['legacy_id'] else None,'privacy_pattern_candidates_not_identity_certification':flags,'privacy_full_semantic_review_required':True,'heldout640_name_hits_local_only':names,'six_task_markers_in_original_body':[s for s in LABELS if s in body],'historical_user_instruction_not_approved_natural_query':True,'original_user_text_not_copied_to_future_QA':True,'license':o['license'],'attribution':o['attribution'],'source_author_and_URL_remain_in_local_primary_only':True,'plot_independence_review_pending':True,'actual_prior_student_training_exposure_not_recomputed':True,'no_blind_holdout_claim':True,'machine_inventory_read_not_human_semantic_read':True,'local_only':True,'not_for_gpu_or_external_upload':True,'training_ready':False,'deployment':False,'new_parent_count':0})
 exact_count=sum(r['exact_original_fulltext_review_found'] for r in rows);variant=sum(bool(r['historic_deidentified_derivative_review_only']) for r in rows)
 assert exact_count==216 and variant==4 and len(rows)==1939
 remaining=[r for r in rows if not r['exact_original_fulltext_review_found']];never_semantic=[r for r in remaining if not r['historic_deidentified_derivative_review_only']]
 assert len(remaining)==1723 and len(never_semantic)==1719
 OUT.mkdir(parents=True)
 def write(name,rr):
  p=OUT/name
  with p.open('x',encoding='utf-8',newline='\n') as f:
   for r in rr:f.write(canon(r)+'\n')
  return {'sha256':sha(p.read_bytes()),'rows':len(rr)}
 outputs={'all1939.index.local-only.jsonl':write('all1939.index.local-only.jsonl',rows),'remaining1723.exact-original-review-pending.local-only.jsonl':write('remaining1723.exact-original-review-pending.local-only.jsonl',remaining),'no1719.source-or-variant-semantic-review-evidence.local-only.jsonl':write('no1719.source-or-variant-semantic-review-evidence.local-only.jsonl',never_semantic)}
 summary={'finished_at':datetime.now().astimezone().isoformat(),'source_scope':'actual1939 historical writing rows selected from frozen elementary train, not full8119','actual1939_parents':1939,'exact_unique_original_body_hashes':len({r['original_body_sha256'] for r in rows}),'source_grade_distribution':dict(Counter(r['source_grade'] for r in rows)),'all1939_actual_train_rows_and_body_hashes_reverified':True,'all1939_bnu_normalized_exact_matches':True,'source_transform_is_existing_footer_and_whitespace_only_not_new_edit':True,'exact_original_fulltext_AI_reviewed':216,'current200_local_judgment_complete':200,'current_editor_candidates':143,'current_isolated':57,'non_editor_faithful_copyedit_approved_current_index_snapshot':70,'historic_original_only_reviewed_without_current_editor_receipt':16,'historic_deidentified_variant_only_reviewed':4,'exact_original_fulltext_review_still_pending':1723,'no_listed_source_or_variant_semantic_review_evidence':1719,'new_parent_count':0,'all_qualified_works_claimed':False,'all1939_proofread_claimed':False,'all_expert_facts_claimed':False,'machine_scan_does_not_expand_semantically_read_count':True,'limited_evidence_snapshot_not_exhaustive_history_search':True,'no_blind_claim':True,'six_task_body_marker_source_rows':sum(bool(r['six_task_markers_in_original_body']) for r in rows),'historical_user_marker_rows':sum(bool(r['historical_user_marker_hits']) for r in rows),'heldout640_name_hit_source_rows':sum(bool(r['heldout640_name_hits_local_only']) for r in rows),'privacy_pattern_candidate_source_rows':sum(bool(r['privacy_pattern_candidates_not_identity_certification']) for r in rows),'zero_external_or_GPU_source_uploads':True,'training_ready':False,'deployment':False,'inputs':INPUTS,'outputs':outputs,'script_sha256':sha(Path(__file__).read_bytes())}
 with (OUT/'manifest.local-only.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({k:v for k,v in summary.items() if k not in {'inputs'}},ensure_ascii=False),flush=True)
if __name__=='__main__':build()
