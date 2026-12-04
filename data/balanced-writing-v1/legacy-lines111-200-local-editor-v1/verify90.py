"""Independent source extraction/hash and literal operation replay. No semantic approval."""
import json,sys
from pathlib import Path
from collections import Counter
from datetime import datetime
OUT=Path(__file__).resolve().parent;sys.path.insert(0,str(OUT.parent/'legacy-lines011-110-local-editor-v1'))
from freeze_remaining import ROOT,JOBS,SOURCES,EXPECTED,TAGS,sha,objsha,canon
assert sha(JOBS.read_bytes())==EXPECTED
rawlines=JOBS.read_text(encoding='utf-8').splitlines();jobs=list(map(json.loads,rawlines));sources=list(map(json.loads,SOURCES.read_text(encoding='utf-8').splitlines()))
def replay(w,operations):
 for o in operations:
  assert sha(w)==o['before_body_sha256'];p=o['apply_current_offset'];assert w[p:p+len(o['before'])]==o['before'];w=w[:p]+o['after']+w[p+len(o['before']):];assert sha(w)==o['after_body_sha256']
 return w
reviews=[];latest={};files={};isolated=[]
for pre in ['lines111-130','lines131-150','lines151-170','lines171-190','lines191-200']:
 for kind in ['reviews','candidates','isolated']:
  p=OUT/(pre+'.'+kind+'.local-only.jsonl');rows=list(map(json.loads,p.read_text(encoding='utf-8').splitlines()));files[p.name]={'sha256':sha(p.read_bytes()),'rows':len(rows)}
  if kind=='reviews':reviews+=rows
  elif kind=='isolated':isolated+=rows
  else:
   for r in rows:
    assert replay(r['original_body'],r['operations'])==r['body_raw'];latest[r['upload_source_line_one_based']]={'path':p.name,'row':r}
p=OUT/'followup8-v2.candidates.local-only.jsonl';rr=list(map(json.loads,p.read_text(encoding='utf-8').splitlines()));files[p.name]={'sha256':sha(p.read_bytes()),'rows':len(rr)}
for r in rr:
 n=r['upload_source_line_one_based'];old=latest[n]['row'];assert old['body_raw_sha256']==r['prior_candidate_body_sha256'];assert replay(old['body_raw'],r['operations_from_prior'])==r['body_raw'];assert replay(r['original_body'],r['operations'])==r['body_raw'];latest[n]={'path':p.name,'row':r}
assert sorted(r['upload_source_line_one_based'] for r in reviews)==list(range(111,201));assert len({r['parent_document_id'] for r in reviews})==90
index=[];quote_flags=[]
for r in reviews:
 n=r['upload_source_line_one_based'];j=jobs[n-1];b=j['prompt'].split('原文：\n',1)[1];m=j['metadata'];ptr=r['source_identity_local_pointer'];s=sources[ptr['line']-1]
 assert sha(b)==r['extracted_body_sha256']==m['teacher_body_sha256'] and b==r['original_body'];assert objsha(j)==r['input_job_sha256'];assert objsha(s)==ptr['row_sha256'];assert r['source_grade']==m['source_grade']==s['source_grade']
 for q in r['literal_evidence']:assert b[q['start']:q['end']]==q['quote']
 c=latest.get(n)
 if c:
  x=c['row'];assert x['source_grade']==m['source_grade'] and x['original_body']==b and x['original_body_sha256']==sha(b) and objsha(j)==x['source_job_sha256'];assert sha(x['body_raw'])==x['body_raw_sha256'];assert not any(t in x['body_raw'] for t in TAGS) and '\r' not in x['body_raw'];assert not x['training_ready'] and not x['deployment'] and not x['independent_review_pass']
  if x['body_raw'].count('“')!=x['body_raw'].count('”'):quote_flags.append(n)
 index.append({'source_line':n,'parent_document_id':r['parent_document_id'],'legacy_id':r['legacy_id'],'source_grade':r['source_grade'],'source_raw_jsonl_line_sha256':sha(rawlines[n-1]),'canonical_job_sha256':objsha(j),'body_sha256':sha(b),'decision':r['decision'],'current_candidate_file':c['path'] if c else None,'current_body_sha256':c['row']['body_raw_sha256'] if c else None,'prior_matches_limited_ledgers':r['prior_review_identity']['matches'],'local_only':True,'training_ready':False,'new_parent_count':0})
assert not quote_flags
p=OUT/'all90.source-candidate-index.local-only.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
 for r in index:f.write(canon(r)+'\n')
files[p.name]={'sha256':sha(p.read_bytes()),'rows':len(index)}
summary={'finished_at':datetime.now().astimezone().isoformat(),'source_sha256':EXPECTED,'source_lines':[111,200],'reviewed_existing_parents':90,'candidate_parents':len(latest),'isolated_parents':len(isolated),'isolated_lines':sorted(r['upload_source_line_one_based'] for r in isolated),'grade_distribution':dict(Counter(r['source_grade'] for r in reviews)),'all_source_body_hashes_and_quote_offsets_match':True,'all_canonical_jobs_and_local_source_rows_match':True,'all_actual_candidate_operation_chains_replayed':True,'all_grade_unchanged':True,'balanced_outer_chinese_quote_counts':True,'quote_count_is_not_semantic_approval':True,'max_candidate_characters':max(len(v['row']['body_raw']) for v in latest.values()),'six_task_markers':0,'CR':0,'prior_hits_only_in_four_limited_ledgers':sum(bool(r['prior_review_identity']['matches']) for r in reviews),'no_exhaustive_prior_history_claim':True,'opened_development_not_blind':True,'source_body_not_uploaded':True,'nothing_sent_to_GPU':True,'self_followup_preferred_lines':[134,145,152,153,156,157,184,200],'files':files,'new_parent_count':0,'local_only':True,'independent_review_required':True,'training_ready':False,'deployment':False}
p=OUT/'all90.verification-summary.local-only.json'
with p.open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False))
