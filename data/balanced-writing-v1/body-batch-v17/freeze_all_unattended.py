import pathlib,subprocess,sys,json,hashlib,collections,datetime
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
S=lambda x:hashlib.sha256(x.encode('utf8') if isinstance(x,str) else x).hexdigest()
R=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
for start in range(2001,3402,100):
 n=86 if start==3401 else 100;end=start+n-1
 result=subprocess.run([sys.executable,str(B/'freeze_unattended_batch_v2.py'),'--source',f'cards.{start}-{end}.programmatic.tsv','--start',str(start),'--out',f'{start}-{end}-mechanical-frozen-v1'],capture_output=True,text=True,encoding='utf8')
 if result.returncode:
  print(result.stdout);print(result.stderr);raise SystemExit(result.returncode)
 print(f'frozen={start}-{end} count={n}',flush=True)
entries=[];cards=[];alljobs=[];allq=[];allhashes=[]
for start in range(1901,3402,100):
 n=86 if start==3401 else 100;end=start+n-1;d=B/f'{start}-{end}-mechanical-frozen-v1';m=json.loads((d/'manifest.json').read_text(encoding='utf8'))
 for name,h in m['outputs'].items():assert S((d/name).read_bytes())==h
 cc,jj,hh,qq=[R(d/name) for name in [f'cards.actual{n}.jsonl','jobs.body.jsonl',f'job-input-hashes.actual{n}.jsonl',f'student-questions.actual{n}.candidate.jsonl']]
 assert len(cc)==len(jj)==len(hh)==len(qq)==n
 for c,j,h,q in zip(cc,jj,hh,qq):
  assert c['original_work_id']==j['id']==h['job_id']==q['parent_document_id']
  assert S(C(c))==h['card_sha256']==q['source_card_sha256']==j['metadata']['source_card_sha256']
  assert S(C(j))==h['job_sha256'] and S(C({k:j[k] for k in ['system','prompt']}))==h['input_sha256']
  assert S(q['final_question'])==q['final_question_sha256'] and not q['query_review_pass'] and q['actual_body_sha256'] is None
  assert not j['metadata']['independent_content_audit_required']
 cards+=cc;alljobs+=jj;allq+=qq;allhashes+=hh
 files={name:dict(path=str((d/name).relative_to(ROOT)).replace('\\','/'),sha256=S((d/name).read_bytes())) for name in [f'cards.actual{n}.jsonl','jobs.body.jsonl',f'job-input-hashes.actual{n}.jsonl',f'student-questions.actual{n}.candidate.jsonl','manifest.json']}
 entries.append(dict(batch_id=f'writing-unattended-{start}-{end}',sequence_start=start,sequence_end=end,count=n,job_ids=[x['id'] for x in jj],jobs_path=files['jobs.body.jsonl']['path'],jobs_sha256=files['jobs.body.jsonl']['sha256'],questions_path=files[f'student-questions.actual{n}.candidate.jsonl']['path'],questions_sha256=files[f'student-questions.actual{n}.candidate.jsonl']['sha256'],batch_manifest_path=files['manifest.json']['path'],batch_manifest_sha256=files['manifest.json']['sha256'],files=files,already_frozen_before_bulk=start==1901,skip_if_job_ids_already_submitted=True,temperature=0,max_output_tokens_cap=m['maximum_output_tokens_cap'],content_audit_status='not independently audited',teacher_only_not_student_training=True))
assert len(entries)==16 and len(cards)==len(alljobs)==len(allq)==len(allhashes)==1586
assert len({x['id'] for x in alljobs})==len({x['content_brief'] for x in cards})==1586
assert [int(x['id'].rsplit('-',1)[1]) for x in alljobs]==list(range(1901,3487))
out=B/'unattended1901-3486-manifest-v1';out.mkdir(exist_ok=False);outputs={}
for name,z in [('batches.actual16.jsonl',entries),('cards.actual1586.jsonl',cards),('jobs.actual1586.jsonl',alljobs),('student-questions.actual1586.candidate.jsonl',allq),('job-input-hashes.actual1586.jsonl',allhashes)]:
 with (out/name).open('x',encoding='utf8',newline='\n') as f:f.write(''.join(C(x)+'\n' for x in z))
 outputs[name]=S((out/name).read_bytes())
summary=dict(created_at=datetime.datetime.now().astimezone().isoformat(),sequence_range=[1901,3486],batch_count=16,total_tasks=1586,already_frozen_included_count=100,new_programmatic_tasks=1486,batch_sizes=[x['count'] for x in entries],grade_counts=dict(collections.Counter(str(x['grade']) for x in cards)),genre_counts=dict(collections.Counter(x['genre'] for x in cards)),max_output_tokens_cap=sum(x['max_output_tokens_cap'] for x in entries),programmatic_component_file='data/balanced-writing-v1/body-batch-v17/programmatic-components.actual1486.jsonl',programmatic_component_file_sha256=S((B/'programmatic-components.actual1486.jsonl').read_bytes()),source_generator_sha256=S((B/'generate_unattended_sources.py').read_bytes()),freezer_v2_sha256=S((B/'freeze_unattended_batch_v2.py').read_bytes()),mechanical_identity_dual_hash_and_file_checks=1586,global_job_ids_unique=True,global_exact_card_briefs_unique=True,content_audit_status='teacher-generated prose planned; not independently audited',independent_content_audit_required=False,semantic_plot_independence_not_certified=True,actual_body_hashes_pending=True,source_parent_target_unchanged=6000,high_grade_declared_scope_target_unchanged=3000,all_remaining_accounting='parent mechanical baseline4214 + already submitted1701-1900(200) + this1586 =6000 before actual body exact dedup; not a completed-body claim',teacher_generation_and_actual_body_exact_dedup_owned_by_parent=True,do_not_submit_already_queued_ids_again=True,gpu_calls_by_this_script=0,student_training_performed=False,training_ready=False,deployment=False,outputs=outputs)
with (out/'manifest.json').open('x',encoding='utf8') as f:f.write(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
print(json.dumps(dict(directory=str(out.relative_to(ROOT)).replace('\\','/'),manifest_sha256=S((out/'manifest.json').read_bytes()),outputs=outputs,grade_counts=summary['grade_counts'],genre_counts=summary['genre_counts'],total_tasks=1586,batch_count=16,max_output_tokens_cap=summary['max_output_tokens_cap']),ensure_ascii=False,indent=2),flush=True)
