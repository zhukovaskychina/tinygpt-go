import json,pathlib,hashlib,collections
B=pathlib.Path('data/balanced-writing-v1/body-batch-v11/701-800-frozen-v1');H=lambda s:hashlib.sha256(s.encode()).hexdigest();F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();read=lambda p:[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
expected={'jobs.body.jsonl':'3761ed478ddcf0ceaa4b0998f6dc7d166578b157cd86b9f753003378218e48b9','cards.actual100.jsonl':'c38b5985ef6c5a312f57f56c731d60da3e19b4540825d073b3ae6716bc44449f','student-questions.actual100.candidate.jsonl':'4105f0c8d4e2d813253f6d81c6342a5a95c6516d2584c31c655d60d028fa98cc'}
for fn,digest in expected.items():assert F(B/fn)==digest
j=read(B/'jobs.body.jsonl');c={x['id']:x for x in read(B/'cards.actual100.jsonl')};q={x['parent_document_id']:x for x in read(B/'student-questions.actual100.candidate.jsonl')}
assert len(j)==len(c)==len(q)==100 and len({x['id'] for x in j})==100 and {x['id'] for x in j}==set(q)
names=json.loads(pathlib.Path('out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf-8'))['forbidden_entities']
for x in j:
 assert not any(n in x['system']+x['prompt']+q[x['id']]['final_question'] for n in names)
 m=x['metadata'];z=c[m['source_card_id']];y=q[x['id']];assert H(json.dumps(z,ensure_ascii=False,sort_keys=True,separators=(',',':')))==m['source_card_sha256']==y['source_card_sha256'];assert H(y['final_question'])==y['final_question_sha256'];assert y['grade']==m['grade'];assert z['content_brief']==m['content_brief'];assert y['actual_body_sha256'] is None
 assert not any(t in x['system']+x['prompt']+y['final_question'] for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
 if 'game' in m.get('writing_subtype',''):print(json.dumps(dict(id=x['id'],prompt=x['prompt'],query=y['final_question'],target=m['actual_teaching_target']),ensure_ascii=False))
print('verified100',dict(collections.Counter(x['metadata']['grade'] for x in j)))
P=pathlib.Path('out/balanced-course-training-20261203/v11-second100-input-identity-verification-v1.json');P.write_text(json.dumps(dict(input_sha256=expected,rows=100,card_job_query_identity_verified=True,full_semantic_card_review_by_root=False,actual_body_review_complete=False,training_ready=False),indent=2),encoding='utf-8')
