"""LOCAL ONLY. Emit already-fully-read batches, never upload or overwrite."""
import difflib,hashlib,json
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; OUT=Path(__file__).resolve().parent
BASE=ROOT/'data/balanced-writing-v1'; JOBS=BASE/'legacy-plain200-v4/frozen/jobs.upload.jsonl'; SOURCES=JOBS.parent/'sources.local-only.jsonl'
EXPECTED='95634efadf01a918ac020db453365c1e5d5c38746f1ad0c672cb849a6a940505'
TAGS=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
def sha(v):return hashlib.sha256(v if isinstance(v,bytes) else v.encode()).hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def objsha(v):return sha(canon(v))
def emit(specfile):
 assert sha(JOBS.read_bytes())==EXPECTED
 jobs=[json.loads(s) for s in JOBS.read_text(encoding='utf-8').splitlines()]
 sources=[json.loads(s) for s in SOURCES.read_text(encoding='utf-8').splitlines()]
 sm={s['legacy_id']:(i+1,s) for i,s in enumerate(sources)}
 # Reuse only provenance identity matches from the first batch, NOT semantic verdicts.
 seed=json.loads((OUT/'first20.reviews.local-only.jsonl').read_text(encoding='utf-8').splitlines()[0])
 ledgers=[]
 for entry in seed['prior_review_identity']['limited_ledgers_checked']:
  p=ROOT/entry['path'];assert sha(p.read_bytes())==entry['sha256'];ledgers.append((entry,[json.loads(x) for x in p.read_text(encoding='utf-8').splitlines()]))
 spec=json.loads(Path(specfile).read_text(encoding='utf-8'));reviews=[];candidates=[];isolated=[]
 for item in spec['items']:
  line=item['line'];job=jobs[line-1];m=job['metadata'];body=job['prompt'].split('原文：\n',1)[1];sl,s=sm[m['legacy_id']]
  assert sha(body)==m['teacher_body_sha256']==s['teacher_body_sha256'] and body==s['teacher_body']
  assert sha(s['original_legacy_body'])==s['original_legacy_body_sha256'] and m['source_grade']==s['source_grade']
  hits=[]
  for entry,rr in ledgers:
   for idx,r in enumerate(rr,1):
    why=[]
    for k in ['source_body_sha256','body_sha256','raw_body_sha256']:
     if isinstance(r.get(k),str) and r[k] in {s['teacher_body_sha256'],s['original_legacy_body_sha256']}:why.append(k)
    if r.get('document_id')==s['document_id'] or r.get('original_work_id')==s['legacy_id']:why.append('id')
    if isinstance(r.get('raw_index_zero_based'),int) and r['raw_index_zero_based']==s['bnu_raw_index']:why.append('bnu_raw_index')
    if why:hits.append({**entry,'line':idx,'row_sha256':objsha(r),'matched_by':why})
  pointer={'file':str(SOURCES.relative_to(ROOT)),'file_sha256':sha(SOURCES.read_bytes()),'line':sl,'row_sha256':objsha(s),'document_id':s['document_id'],'bnu_raw_index_zero_based':s['bnu_raw_index'],'bnu_raw_row_sha256':s['bnu_raw_row_sha256'],'original_legacy_body_sha256':s['original_legacy_body_sha256']}
  quotes=item['quotes'];assert all(q in body for q in quotes),(line,quotes)
  r={'upload_source_line_one_based':line,'legacy_id':m['legacy_id'],'parent_document_id':m['original_work_id'],'source_grade':m['source_grade'],'source_grade_unchanged':True,'source_title_local_only':m['title'],'source_title_not_gold_query':True,'reviewer_editor':'legacy_review AI; faithful local editor, not independent approver or human expert','reviewed_at':datetime.now().astimezone().isoformat(),'input_file':str(JOBS.relative_to(ROOT)),'input_file_sha256':EXPECTED,'input_job_sha256':objsha(job),'body_extracted_after_literal_marker':'原文：\n','extracted_body_sha256':sha(body),'source_job_body_hash_matches':True,'source_identity_local_pointer':pointer,'source_attribution':m['source_attribution'],'license':m['source_license'],'license_basis':'frozen supplied source metadata, not new legal verification','original_body':body,'decision':item['decision'],'reason':item['reason'],'literal_evidence':[{'quote':q,'start':body.index(q),'end':body.index(q)+len(q)} for q in quotes],'prior_review_identity':{'limited_ledgers_checked':[e for e,_ in ledgers],'matches':hits,'no_prior_semantic_review_found_in_these_ledgers_only':not hits,'not_exhaustive_history_search':True,'preexisting_legacy1939_parent':True,'opened_current_development':True,'blind_holdout':False},'privacy_findings':item.get('privacy_findings',[]),'privacy_independent_recheck_required':True,'fact_scope_notes':item.get('fact_scope_notes',[]),'not_for_gpu_or_external_upload':True,'local_only':True,'expert_fact_review_claimed':False,'training_ready':False,'deployment':False,'new_parent_count':0}
  reviews.append(r)
  if 'new_body' not in item:isolated.append(r);continue
  new=item['new_body'];assert not any(t in new for t in TAGS) and '\r' not in new
  working=body;operations=[];shift=0
  for tag,i1,i2,j1,j2 in difflib.SequenceMatcher(a=body,b=new,autojunk=False).get_opcodes():
   if tag=='equal':continue
   old=body[i1:i2];after=new[j1:j2];pos=i1+shift;assert working[pos:pos+len(old)]==old
   bsha=sha(working);working=working[:pos]+after+working[pos+len(old):]
   operations.append({'kind':tag,'original_start':i1,'original_end':i2,'candidate_start':j1,'candidate_end':j2,'apply_current_offset':pos,'before':old,'after':after,'before_body_sha256':bsha,'after_body_sha256':sha(working),'reason':'faithful proofreading; per-parent scope and retained uncertainty in receipt; no new event or ending'})
   shift+=len(after)-len(old)
  assert working==new
  candidates.append({'upload_source_line_one_based':line,'legacy_id':m['legacy_id'],'parent_document_id':m['original_work_id'],'source_grade':m['source_grade'],'source_title_local_only':m['title'],'input_file_sha256':EXPECTED,'source_job_sha256':objsha(job),'source_identity_local_pointer':pointer,'original_body_sha256':sha(body),'body_raw_sha256':sha(new),'original_body':body,'body_raw':new,'operations':operations,'full_unified_diff':''.join(difflib.unified_diff(body.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='deidentified-legacy-source',tofile='faithful-local-editorial-candidate')),'original_characters':len(body),'candidate_characters':len(new),'length_change_is_proofreading_not_new_grade':True,'event_roles_numbers_ending_preservation_note':item['reason'],'source_attribution':m['source_attribution'],'license':m['source_license'],'author_original_attribution_local_pointer':pointer,'source_title_query_mismatch_review_required':item.get('title_mismatch',False),'privacy_findings':r['privacy_findings'],'fact_scope_notes':r['fact_scope_notes'],'age_content_review_pending':item.get('age_content_review_pending',False),'editor':'legacy_review AI','editor_is_not_independent_approver':True,'independent_review_pass':False,'local_only':True,'not_for_gpu_or_external_upload':True,'privacy_independent_recheck_required':True,'training_ready':False,'deployment':False,'new_parent_count':0})
 files={}
 for kind,rr in [('reviews',reviews),('candidates',candidates),('isolated',isolated)]:
  p=OUT/(spec['prefix']+'.'+kind+'.local-only.jsonl')
  with p.open('x',encoding='utf-8',newline='\n') as f:
   for r in rr:f.write(canon(r)+'\n')
  files[kind]={'rows':len(rr),'sha256':sha(p.read_bytes()),'path':str(p.relative_to(ROOT))}
 manifest={'source_lines':[r['upload_source_line_one_based'] for r in reviews],'input_sha256':EXPECTED,'source_spec_sha256':sha(Path(specfile).read_bytes()),'reviewed_original_parents':len(reviews),'faithful_local_candidates':len(candidates),'isolated':len(isolated),'isolated_lines':[r['upload_source_line_one_based'] for r in isolated],'all_extracted_body_sha_matches':True,'all_operation_chains_replayed':True,'known_prior_review_hits_in_limited_ledgers':sum(bool(r['prior_review_identity']['matches']) for r in reviews),'files':files,'new_parent_count':0,'not_blind_not_new_works':True,'training_ready':False,'deployment':False,'local_only':True,'nothing_uploaded_to_gpu_or_external_api':True}
 p=OUT/(spec['prefix']+'.manifest.local-only.json')
 with p.open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(manifest,ensure_ascii=False))
if __name__=='__main__':
 import sys
 emit(sys.argv[1])
