import json,pathlib,hashlib,collections
B=pathlib.Path('data/balanced-writing-v1/body-batch-v11/601-700-frozen-v1');H=lambda s:hashlib.sha256(s.encode()).hexdigest();F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();read=lambda p:[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
expected={'jobs.body.jsonl':'2945c5ad74ede8f23495560cd12af852f0cb0217fce7f2f786b2c6ce9967cc06','cards.actual100.jsonl':'8479cbe13ef47f22aad6602f03354578e7d4cdd0f1dcf776f749f256dfeaa5a1','student-questions.actual100.candidate.jsonl':'d425732cda2a21a018d02904b7dad5782e64f066114bfa69b2c76d3f643bdc2e'}
for fn,digest in expected.items():assert F(B/fn)==digest
j=read(B/'jobs.body.jsonl');c={x['id']:x for x in read(B/'cards.actual100.jsonl')};q={x['parent_document_id']:x for x in read(B/'student-questions.actual100.candidate.jsonl')}
assert len(j)==len(c)==len(q)==100 and len({x['id'] for x in j})==100 and {x['id'] for x in j}==set(q)
for x in j:
 m=x['metadata'];z=c[m['source_card_id']];y=q[x['id']];assert H(json.dumps(z,ensure_ascii=False,sort_keys=True,separators=(',',':')))==m['source_card_sha256']==y['source_card_sha256'];assert H(y['final_question'])==y['final_question_sha256'];assert y['grade']==m['grade'];assert z['content_brief']==m['content_brief'];assert y['actual_body_sha256'] is None
 assert not any(t in x['system']+x['prompt']+y['final_question'] for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
 if 'game' in m.get('writing_subtype',''):print(json.dumps(dict(id=x['id'],prompt=x['prompt'],query=y['final_question'],target=m['actual_teaching_target']),ensure_ascii=False))
print('verified100',dict(collections.Counter(x['metadata']['grade'] for x in j)))
P=pathlib.Path('out/balanced-course-training-20261203/v11-first100-input-identity-verification-v1.json');P.write_text(json.dumps(dict(input_sha256=expected,rows=100,card_job_query_identity_verified=True,full_semantic_card_review_by_root=False,actual_body_review_complete=False,training_ready=False),indent=2),encoding='utf-8')
