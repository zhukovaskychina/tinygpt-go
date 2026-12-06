"""Local evidence only: independent re-extraction + every actual edit chain replay."""
import difflib,json,re
from collections import Counter
from datetime import datetime
from freeze_remaining import ROOT,OUT,JOBS,SOURCES,EXPECTED,TAGS,sha,objsha,canon
assert sha(JOBS.read_bytes())==EXPECTED
rawlines=JOBS.read_text(encoding='utf-8').splitlines();jobs=list(map(json.loads,rawlines))
source_records=list(map(json.loads,SOURCES.read_text(encoding='utf-8').splitlines()))
def replay(w,ops):
 for op in ops:
  assert sha(w)==op['before_body_sha256']
  if 'apply_current_offset' in op:
   p=op['apply_current_offset'];assert w[p:p+len(op['before'])]==op['before'];w=w[:p]+op['after']+w[p+len(op['before']):]
  else:
   assert w.count(op['before'])==op['count'];w=w.replace(op['before'],op['after'])
  assert sha(w)==op['after_body_sha256']
 return w
prefixes=['first20','lines031-050','lines051-070','lines071-090','lines091-110']
reviews=[];versions={};isolated=[]
for prefix in prefixes:
 rr=[json.loads(s) for s in (OUT/(prefix+'.reviews.local-only.jsonl')).read_text(encoding='utf-8').splitlines()];reviews+=rr
 cc=[json.loads(s) for s in (OUT/(prefix+'.candidates.local-only.jsonl')).read_text(encoding='utf-8').splitlines()]
 for c in cc:
  assert replay(c['original_body'],c['operations'])==c['body_raw'];assert sha(c['body_raw'])==c['body_raw_sha256']
  versions[c['upload_source_line_one_based']]={'path':prefix+'.candidates.local-only.jsonl','row':c}
 isolated +=[json.loads(s) for s in (OUT/(prefix+'.isolated.local-only.jsonl')).read_text(encoding='utf-8').splitlines()]
for name in ['first20.followup2-v2.candidates.local-only.jsonl','remaining80.followup4-v2.candidates.local-only.jsonl']:
 for c in map(json.loads,(OUT/name).read_text(encoding='utf-8').splitlines()):
  n=c['upload_source_line_one_based'];prior=versions[n]['row'];assert sha(prior['body_raw'])==c['prior_candidate_body_sha256']
  if 'operations_from_prior' in c and 'apply_current_offset' in c['operations_from_prior'][0]:assert replay(prior['body_raw'],c['operations_from_prior'])==c['body_raw']
  else:assert replay(prior['body_raw'],c['operations_from_prior'])==c['body_raw']
  # first20 followup retains source->v1 operations; v2 uses full current source chain.
  if name.startswith('remaining80'):assert replay(c['original_body'],c['operations'])==c['body_raw']
  assert sha(c['body_raw'])==c['body_raw_sha256'];versions[n]={'path':name,'row':c}
assert sorted(r['upload_source_line_one_based'] for r in reviews)==list(range(11,111))
assert len({r['parent_document_id'] for r in reviews})==100
index=[]
for r in reviews:
 n=r['upload_source_line_one_based'];j=jobs[n-1];b=j['prompt'].split('原文：\n',1)[1];m=j['metadata']
 assert b==r['original_body'] and sha(b)==m['teacher_body_sha256']==r['extracted_body_sha256']
 assert objsha(j)==r['input_job_sha256'] and r['source_grade']==m['source_grade']
 ptr=r['source_identity_local_pointer'];s=source_records[ptr['line']-1];assert objsha(s)==ptr['row_sha256'];assert s['legacy_id']==r['legacy_id']
 for q in r['literal_evidence']:assert b[q['start']:q['end']]==q['quote']
 assert not r['training_ready'] and not r['deployment'] and r['local_only']
 c=versions.get(n)
 if c:
  x=c['row'];assert x['original_body']==b and x['source_grade']==m['source_grade'] and objsha(j)==x['source_job_sha256']
  assert not x['independent_review_pass'] and not x['training_ready'] and not x['deployment']
  assert not any(t in x['body_raw'] for t in TAGS) and '\r' not in x['body_raw']
 index.append({'source_line':n,'parent_document_id':r['parent_document_id'],'legacy_id':r['legacy_id'],'source_grade':r['source_grade'],'input_raw_jsonl_line_sha256':sha(rawlines[n-1]),'input_canonical_job_sha256':objsha(j),'body_sha256':sha(b),'decision':r['decision'],'latest_editor_candidate':c['path'] if c else None,'latest_body_sha256':c['row']['body_raw_sha256'] if c else None,'prior_ledger_matches':r['prior_review_identity']['matches'],'local_only':True,'training_ready':False,'new_parent_count':0})

# Parent's isolated root followup to line28: review own prior-base relationship transparently.
rp=OUT/'root-line028-followup1-v3/body-line028.local-only.candidate.jsonl';assert sha(rp.read_bytes())=='bacb42f5e0d1d11979fce5870f6ecfd47e19f579763c1799f445c91dcc2a0046'
rootrow=json.loads(rp.read_text(encoding='utf-8'));base=versions[28]['row'];assert base['body_raw_sha256']==rootrow['prior_candidate_body_sha256']
assert replay(rootrow['original_body'],rootrow['operations'])!=rootrow['body_raw'] # field is inherited source->v1, not falsely called full current chain
w=replay(rootrow['original_body'],rootrow['operations']);w=replay(w,rootrow['prior_editor_operations_from_prior']);assert w==base['body_raw']
w=replay(w,rootrow['operations_from_prior']);assert w==rootrow['body_raw'] and sha(w)==rootrow['body_raw_sha256']
assert w.endswith('从此，它们再也没有出去，就在家里玩耍。')
expected_diff=''.join(difflib.unified_diff(base['body_raw'].splitlines(keepends=True),w.splitlines(keepends=True),fromfile='editor-v2',tofile='root-v3'))
root_receipt={'source_file':str(rp.relative_to(ROOT)),'source_file_sha256':sha(rp.read_bytes()),'source_row_sha256':objsha(rootrow),'source_job_sha256':rootrow['source_job_sha256'],'original_body_sha256':rootrow['original_body_sha256'],'prior_body_sha256':base['body_raw_sha256'],'current_body_sha256':sha(w),'original_body':rootrow['original_body'],'prior_body':base['body_raw'],'current_body':w,'reviewer':'legacy_review AI, author of previous proofreading base; NOT independent of entire prose; independent of root final dedup operation only','scope':'root final exact repetition deletion, full prose continuity reread; earlier body independently reviewed by root','decision_on_body_followup':'faithful_dedup_accept_with_attribution_limit','evidence':[{'quote':'从此，它们再也没有出去，就在家里玩耍。','reason':'原永久不外出结局仍完整，未改积极新结尾；仅同义重复去除'}],'all_three_stages_replayed':True,'metadata_correction_required':{'field':'full_unified_diff_from_prior','issue':'inherited v1->v2 tense diff; does not describe this final v2->v3 dedup','correct_v2_to_v3_diff':expected_diff},'source_not_modified':True,'local_only':True,'training_ready':False,'deployment':False,'new_parent_count':0}
def write(name,rows):
 p=OUT/name
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for row in rows:f.write(canon(row)+'\n')
 return {'path':name,'rows':len(rows),'sha256':sha(p.read_bytes())}
files={'all100_index':write('all100.source-candidate-index.local-only.jsonl',index),'line028_followup_review':write('line028-root-followup-review.local-only.jsonl',[root_receipt])}
manifest={'finished_at':datetime.now().astimezone().isoformat(),'source_file':str(JOBS.relative_to(ROOT)),'source_file_sha256':EXPECTED,'source_lines':[11,110],'reviewed_original_parents':100,'grade_distribution':dict(Counter(r['source_grade'] for r in reviews)),'editor_candidates':len(versions),'isolated':len(isolated),'isolated_source_lines':sorted(r['upload_source_line_one_based'] for r in isolated),'candidate_versions_overrides':{'first20':[21,28],'remaining80':[100,101,104,110],'root_line028':'candidate body dedup rechecked here; parent operation not counted new parent; provenance diff field erratum retained'},'all_extracted_source_sha_matches':True,'all_literal_quote_offsets_match':True,'all_current_editor_chains_replayed':True,'all_source_grade_unchanged':True,'six_task_markers_in_candidate_bodies':0,'CR_in_candidate_bodies':0,'max_candidate_characters':max(len(v['row']['body_raw']) for v in versions.values()),'known_prior_review_hits_in_four_limited_ledgers':sum(bool(r['prior_review_identity']['matches']) for r in reviews),'not_exhaustive_history_search':True,'all_preexisting_legacy1939':True,'opened_development_not_blind':True,'privacy_residual_held_local_source_lines':[14,88,106,107],'author_class_footer_removed_candidate_source_line':23,'source_or_wordcount_title_requires_natural_query_review':[23,27,33,34,47],'source_fragment_scope_requires_review':[23,52,87,95],'local_only':True,'no_full_source_sent_externally':True,'external_search_only_abstract_animal_knowledge_keywords':True,'nothing_sent_to_gpu':True,'files':files,'editor_is_not_independent_approver':True,'independent_content_admission_not_claimed':True,'expert_all_facts_approved':False,'new_parent_count':0,'training_ready':False,'deployment':False}
p=OUT/'all100.verification-summary.local-only.json'
with p.open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(manifest,ensure_ascii=False))
