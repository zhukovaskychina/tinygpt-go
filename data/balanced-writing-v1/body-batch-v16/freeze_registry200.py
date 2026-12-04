import collections,datetime,hashlib,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
S=lambda x:hashlib.sha256(x.encode('utf8') if isinstance(x,str) else x).hexdigest()
R=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
cards=[];sources={}
for dirname in ['1601-1700-mechanical-frozen-v1','1701-1800-mechanical-frozen-v1']:
 d=B/dirname;m=json.loads((d/'manifest.json').read_text(encoding='utf8'))
 assert m['mechanical_gate_only'] and not m['independent_content_audit_required']
 for n,h in m['outputs'].items():assert S((d/n).read_bytes())==h
 c,j,h,q=[R(d/n) for n in ['cards.actual100.jsonl','jobs.body.jsonl','job-input-hashes.actual100.jsonl','student-questions.actual100.candidate.jsonl']]
 assert len(c)==len(j)==len(h)==len(q)==100
 for a,b,z,v in zip(c,j,h,q):
  assert a['original_work_id']==b['id']==z['job_id']==v['parent_document_id']
  assert S(C(a))==z['card_sha256']==b['metadata']['source_card_sha256']==v['source_card_sha256']
  assert S(C(b))==z['job_sha256'] and S(C({k:b[k] for k in ['system','prompt']}))==z['input_sha256']
  assert S(v['final_question'])==v['final_question_sha256'] and not v['query_review_pass'] and v['actual_body_sha256'] is None
  assert not b['metadata']['independent_content_audit_required'] and not v['independent_query_review_required']
 cards+=c
 for n in ['cards.actual100.jsonl','jobs.body.jsonl','student-questions.actual100.candidate.jsonl','manifest.json']:
  p=d/n;sources[str(p.relative_to(ROOT)).replace('\\','/')]=S(p.read_bytes())
assert len(cards)==len({x['id'] for x in cards})==len({x['original_work_id'] for x in cards})==len({x['content_brief'] for x in cards})==200
assert collections.Counter(x['grade'] for x in cards)=={4:50,5:60,6:90}
out=B/'cards200-registry-v1';out.mkdir(exist_ok=False)
with (out/'registry.actual200.jsonl').open('x',encoding='utf8') as f:f.write(''.join(C(x)+'\n' for x in cards))
summary=dict(created_at=datetime.datetime.now().astimezone().isoformat(),card_count=200,grade_counts=dict(collections.Counter(str(x['grade']) for x in cards)),genre_counts=dict(collections.Counter(x['genre'] for x in cards)),scope_counts=dict(collections.Counter(x['artifact_scope'] for x in cards)),reading_reflection_targets=20,reading_approach_counts=dict(collections.Counter(x['reflection_approach'] for x in cards if x['writing_subtype']=='reading_reflection')),direct_document_targets=10,ordinary_fantasy_targets=170,game_introduction_targets=0,mechanical_gate_only=True,content_audit_status='teacher-generated prose planned; not independently audited',independent_content_audit_required=False,nearest_neighbor_review_required=False,body_approval_count=None,independent_completed_work_count=None,questions_independent_pass=False,actual_body_hashes_unknown=True,source_files=sources,registry_sha256=S((out/'registry.actual200.jsonl').read_bytes()),global_essay_course_coefficient_unchanged=True,new_parent_counts_must_not_count_renames_or_question_variants=True,gpu_calls_by_card_author=0,student_training_performed=False,training_ready=False,deployment=False)
with (out/'summary.json').open('x',encoding='utf8') as f:f.write(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
print(json.dumps(dict(registry_sha256=summary['registry_sha256'],summary_sha256=S((out/'summary.json').read_bytes()),persisted_jobs_dual_hash_identity_verified=200,source_file_hashes_verified=len(sources),reading_focus_count=len(summary['reading_approach_counts']),content_audit_status=summary['content_audit_status']),ensure_ascii=False,indent=2))
