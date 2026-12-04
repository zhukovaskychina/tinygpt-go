"""Local hashes and edit replay; prior teacher diagnostics do not approve this edit."""
import json,sys
from pathlib import Path
from datetime import datetime
OUT=Path(__file__).resolve().parent;sys.path.insert(0,str(OUT.parent/'legacy-lines011-110-local-editor-v1'))
from freeze_remaining import ROOT,JOBS,SOURCES,EXPECTED,TAGS,sha,objsha,canon
assert sha(JOBS.read_bytes())==EXPECTED
jobs=list(map(json.loads,JOBS.read_text(encoding='utf-8').splitlines()));ss=list(map(json.loads,SOURCES.read_text(encoding='utf-8').splitlines()))
rr=list(map(json.loads,(OUT/'lines001-010.reviews.local-only.jsonl').read_text(encoding='utf-8').splitlines()));cc=list(map(json.loads,(OUT/'lines001-010.candidates.local-only.jsonl').read_text(encoding='utf-8').splitlines()))
assert [r['upload_source_line_one_based'] for r in rr]==list(range(1,11))
for r in rr:
 j=jobs[r['upload_source_line_one_based']-1];b=j['prompt'].split('原文：\n',1)[1];assert b==r['original_body'];assert sha(b)==r['extracted_body_sha256']==j['metadata']['teacher_body_sha256'];assert objsha(j)==r['input_job_sha256'];assert objsha(ss[r['source_identity_local_pointer']['line']-1])==r['source_identity_local_pointer']['row_sha256']
 for q in r['literal_evidence']:assert b[q['start']:q['end']]==q['quote']
for r in cc:
 b=r['original_body']
 for o in r['operations']:
  assert sha(b)==o['before_body_sha256'];p=o['apply_current_offset'];assert b[p:p+len(o['before'])]==o['before'];b=b[:p]+o['after']+b[p+len(o['before']):];assert sha(b)==o['after_body_sha256']
 assert b==r['body_raw'] and sha(b)==r['body_raw_sha256'];assert not any(t in b for t in TAGS) and '\r' not in b and b.count('“')==b.count('”');assert r['source_grade']==jobs[r['upload_source_line_one_based']-1]['metadata']['source_grade'];assert not r['training_ready'] and not r['deployment'] and not r['independent_review_pass']
diagnostic=ROOT/'out/balanced-course-training-20261203/teacher-service-v2-qwen3-control/completed-controls-2to5/resident-v2-qwen3-control/0003_legacy_plain10.raw.jsonl'
summary={'finished_at':datetime.now().astimezone().isoformat(),'source_sha256':EXPECTED,'source_lines':[1,10],'reviewed_existing_parents':10,'faithful_editor_candidates':len(cc),'isolated':10-len(cc),'isolated_lines':[1,2,3,7],'all_body_job_source_hashes_match':True,'all_literal_quote_offsets_match':True,'all_actual_operations_replayed':True,'grade_unchanged':True,'six_task_markers':0,'CR':0,'max_candidate_characters':max(len(r['body_raw']) for r in cc),'all_already_opened_diagnostic_sources_per_parent_authorization':True,'known_local_diagnostic_raw':{'path':str(diagnostic.relative_to(ROOT)),'exists':diagnostic.exists(),'sha256':sha(diagnostic.read_bytes()) if diagnostic.exists() else None,'old_diagnostic_output_is_not_current_proofreading_approval':True},'limited_four_ledgers_do_not_exhaust_other_history':True,'new_parent_count':0,'blind_holdout':False,'local_only':True,'no_source_uploaded_to_GPU_or_external_service':True,'independent_review_required':True,'training_ready':False,'deployment':False}
p=OUT/'first10.verification-summary.local-only.json'
with p.open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False))
