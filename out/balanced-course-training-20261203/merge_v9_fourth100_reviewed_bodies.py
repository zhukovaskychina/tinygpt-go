import collections,hashlib,json
from pathlib import Path
B=Path('data/balanced-writing-v1');V=B/'body-batch-v9';sources={};H=lambda b:hashlib.sha256(b).hexdigest()
def read(rel):
 p=B/rel;sources[str(p)]=H(p.read_bytes());return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
original={x['job']['id']:x for x in read('body-batch-v9/301-400-full-review-input-v1/all100.full-review.input.jsonl')};selected={}
def add(r,body,digest,receipt,kind):
 parent=r['parent_document_id'];assert parent in original and parent not in selected;assert H(body.encode())==digest;m=original[parent]['job']['metadata'];flat=''.join(s.strip() for s in body.splitlines() if s.strip());assert not any(t in body for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
 selected[parent]=dict(parent_document_id=parent,original_work_id=parent,sequence=original[parent]['sequence'],title=m['title'],grade=m['grade'],genre=m['genre'],artifact_scope=m['artifact_scope'],source_card_brief=m['content_brief'],selected_version=kind,body_raw=body,body_raw_sha256=digest,derived_single_paragraph_body=flat,derived_single_paragraph_sha256=H(flat.encode()),body_content_review_pass=True,content_approval_receipt=receipt,source_job_sha256=original[parent]['raw']['job_sha256'],query_review_pass=False,source_card_all_details_pass=None,split='pending final group split freeze',global_near_duplicate_review_pass=False,independent_plot_certified=False,go_final_encoder_verified=False,student_stop_verified=False,training_ready=False,deployment=False)
rel='body-batch-v9/301-350-legacy-independent-v1/original-reviews.actual50.jsonl'
for r in read(rel):
 if r['original_editorial_verdict']=='accept':add(r,r['body_raw'],r['source_body_sha256'],rel,'teacher original; legacy independent fulltext review')
assert len(selected)==33
rel='body-batch-v9/301-350-edits16-root-independent-v1/reviews.actual16.jsonl'
for r in read(rel):
 if r['decision']=='accept_edited_body_candidate':add(r,r['body_raw'],r['body_raw_sha256'],rel,'legacy edited; root independent fulltext review')
assert len(selected)==48
r=read('body-batch-v9/301-350-root-followup1-v3/earmuffs-seq335.candidate.jsonl')[0];rel='followup-leaf-earmuffs-independent-essay-scale-v1/reviews.actual2.jsonl';v=next(x for x in read(rel) if x['parent_document_id']==r['parent_document_id']);assert v['body_review_pass'] and v['body_sha256']==r['body_raw_sha256'];add(r,r['body_raw'],r['body_raw_sha256'],rel,'root quantity word followup; essay independent fulltext review')
rel='body-batch-v9/351-400-root-independent-v1/reviews.actual50.jsonl'
for r in read(rel):
 if r['decision']=='accept_original_candidate':add(r,r['body_raw'],r['body_raw_sha256'],rel,'teacher original; root fulltext review')
assert len(selected)==67
rel='body-batch-v9/351-400-root-editor26-independent-v1/reviews.actual26.jsonl'
for r in read(rel):
 if r['decision']=='accept':
  x=r['full_root_candidate'];assert x['parent_document_id']==r['parent_document_id'];add(r,x['body_raw'],x['body_raw_sha256'],rel,'root edited; comprehensive independent fulltext review')
assert len(selected)==91
rel='body-batch-v9/351-400-root-followup2-independent-v1/reviews.actual2.jsonl'
for r in read(rel):
 assert r['decision']=='accept';x=r['full_root_candidate'];assert x['parent_document_id']==r['parent_document_id'];add(r,x['body_raw'],x['body_raw_sha256'],rel,'root followup2 v2; comprehensive independent fulltext review')
assert len(selected)==93 and len({x['body_raw_sha256'] for x in selected.values()})==93
D=V/'fourth100-body-content-reviewed93-v1';D.mkdir();p=D/'parents.actual93.content-reviewed.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in sorted(selected.values(),key=lambda x:x['sequence'])),encoding='utf-8');m=dict(source_request_parents=100,content_reviewed_parent_versions=93,excluded_parent_ids=sorted(set(original)-set(selected)),grades=dict(collections.Counter(x['grade'] for x in selected.values())),genres=dict(collections.Counter(x['genre'] for x in selected.values())),raw_body_characters=sum(len(x['body_raw']) for x in selected.values()),sha256=H(p.read_bytes()),source_sha256=sources,qualified_independent_work_count=None,formal_training_ready=0,exposure_frozen=False);(D/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in m.items() if k!='source_sha256'},ensure_ascii=False))
