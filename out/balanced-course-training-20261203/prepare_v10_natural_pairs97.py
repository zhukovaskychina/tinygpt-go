import json,hashlib,pathlib,collections
B=pathlib.Path('data/balanced-writing-v1/body-batch-v10');sources={};H=lambda s:hashlib.sha256(s.encode()).hexdigest()
def read(rel):
 p=B/rel;sources[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest();return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
original={x['job']['id']:x for x in read('401-500-full-review-input-v1/all100.full-review.input.jsonl')};selected={}
def add(r,body,sha,receipt,approved):
 parent=r['parent_document_id'];assert parent in original and parent not in selected and H(body)==sha;o=original[parent];m=o['job']['metadata'];flat=''.join(s.strip() for s in body.splitlines() if s.strip());selected[parent]=dict(parent_document_id=parent,original_work_id=parent,sequence=o['sequence'],title=m['title'],grade=m['grade'],genre=m['genre'],artifact_scope=m['artifact_scope'],writing_subtype=m['writing_subtype'],source_card_brief=m['content_brief'],source_job=o['job'],source_job_sha256=o['raw']['job_sha256'],body_raw=body,body_raw_sha256=sha,derived_single_paragraph_body=flat,derived_single_paragraph_sha256=H(flat),prior_body_independent_approval=approved,prior_body_receipt=receipt,query_independently_reviewed=False,training_ready=False,deployment=False,new_parent_count=0)
rel='401-450-comprehensive-independent-v1/reviews.actual50.jsonl'
for r in read(rel):
 if r['decision']=='accept':
  o=original[r['parent_document_id']];assert o['body_raw_sha256']==r['body_raw_sha256'];add(r,o['body_raw'],o['body_raw_sha256'],rel,True)
assert len(selected)==37
rel='401-450-edits13-root-independent-v1/reviews.actual13.jsonl'
for r in read(rel):assert r['decision']=='accept_edited_body_candidate';add(r,r['body_raw'],r['body_raw_sha256'],rel,True)
rel='451-500-root-independent-v1/reviews.actual50.jsonl'
for r in read(rel):
 if r['decision']=='accept_original_body_candidate':add(r,r['body_raw'],r['body_raw_sha256'],rel,True)
assert len(selected)==80
rel='451-500-root-editor-v1/edits.actual17.candidate.jsonl'
for r in read(rel):add(r,r['body_raw'],r['body_raw_sha256'],rel,False)
assert len(selected)==97
out=[]
for r in sorted(selected.values(),key=lambda x:x['sequence']):
 if r['genre']=='应用文':
  brief=r['source_card_brief']
  if r['sequence']==405:brief=brief.replace('十一点原地结束','十一点回社区门口的原集合地点结束')
  q=f'请根据下面虚构情境写一份适合小学{r["grade"]}年级阅读的文书示范稿，只写正文：{brief}'
 elif r['writing_subtype']=='reading_reflection':
  q=f'请根据下面原创虚构故事的梗概，写一篇适合小学{r["grade"]}年级阅读的感想，题目是《{r["title"]}》。可以适当展开与梗概一致的细节，分清故事情节和读者感受，只写正文。材料：{r["source_card_brief"]}'
 else:
  genre='幻想故事' if r['genre']=='想象' else r['genre']+'习作';q=f'请写一篇适合小学{r["grade"]}年级阅读的{genre}，题目是《{r["title"]}》。可以使用虚构情境，只写正文。'
 r.update(query_id=r['parent_document_id']+'-natural-q1',question=q,question_sha256=H(q),messages=[dict(role='user',content=q),dict(role='assistant',content=r['derived_single_paragraph_body'])],query_author='root AI; draft not independent review',source_card_all_details_pass=None,global_near_duplicate_review_pass=False,independent_plot_certified=False,go_final_encoder_verified=False,student_stop_verified=False,split='pending final group split freeze')
 assert not any(t in m['content'] for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】') for m in r['messages']);out.append(r)
D=B/'natural-query97-candidate-v1';D.mkdir();p=D/'pairs.actual97.candidate.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8');m=dict(rows=97,parents=97,prior_body_approved=80,body_edits_pending_independent_review=17,query_independently_reviewed=0,held_original_parent_ids=sorted(set(original)-set(selected)),source_sha256=sources,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),formal_training_ready=0,teacher_finished_not_student_pass=True);(D/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in m.items() if k!='source_sha256'},ensure_ascii=False))
