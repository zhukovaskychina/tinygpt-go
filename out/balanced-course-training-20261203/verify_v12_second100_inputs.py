import json,pathlib,hashlib,collections
B=pathlib.Path('data/balanced-writing-v1/body-batch-v12/901-1000-frozen-v1');H=lambda s:hashlib.sha256(s.encode()).hexdigest();F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();read=lambda p:[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
expected={'jobs.body.jsonl':'9984c43d6b5c69d9f970e140cb4ce8e0da46e5958542cb1ea267309c3e386cc2','cards.actual100.jsonl':'a61e1cdcbb0bc87564b5c4c5e2a69a30fa1ba5d1b2d0fd04e9201e6542e1b194','student-questions.actual100.candidate.jsonl':'fee1e9ec214105527005789637a9b7f7e7eaddc6edf31b7591c9e76ea7f6bd59'}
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
P=pathlib.Path('out/balanced-course-training-20261203/v12-second100-input-identity-verification-v1.json');P.write_text(json.dumps(dict(input_sha256=expected,rows=100,card_job_query_identity_verified=True,full_semantic_card_review_by_root=False,actual_body_review_complete=False,training_ready=False),indent=2),encoding='utf-8')
