import collections,hashlib,json
from pathlib import Path
B=Path('data/balanced-writing-v1/body-batch-v9');sources={};H=lambda b:hashlib.sha256(b).hexdigest()
def read(rel):
 p=B/rel;sources[str(p)]=H(p.read_bytes());return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
original={x['job']['id']:x for x in read('101-200-full-review-input-v1/all100.full-review.input.jsonl')};selected={}
def add(r,body,digest,receipt,kind):
 parent=r['parent_document_id'];assert parent in original and parent not in selected;assert H(body.encode())==digest;m=original[parent]['job']['metadata'];assert r['grade']==m['grade'];flat=''.join(s.strip() for s in body.splitlines() if s.strip());assert not any(t in body for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
 selected[parent]=dict(parent_document_id=parent,original_work_id=parent,sequence=r['sequence'],title=r.get('title',m['title']),grade=m['grade'],genre=m['genre'],artifact_scope=m['artifact_scope'],source_card_brief=m['content_brief'],selected_version=kind,body_raw=body,body_raw_sha256=digest,derived_single_paragraph_body=flat,derived_single_paragraph_sha256=H(flat.encode()),body_content_review_pass=True,content_approval_receipt=receipt,source_job_sha256=original[parent]['raw']['job_sha256'],query_review_pass=False,source_card_all_details_pass=None,split='pending final group split freeze',global_near_duplicate_review_pass=False,independent_plot_certified=False,go_final_encoder_verified=False,student_stop_verified=False,training_ready=False,deployment=False)
rel='101-150-legacy-independent-v1/original-reviews.actual50.jsonl'
for r in read(rel):
 if r['original_editorial_verdict']=='accept':add(r,r['body_raw'],r['source_body_sha256'],rel,'teacher original; legacy independent fulltext review')
assert len(selected)==22
rel='101-150-edits26-root-independent-v1/reviews.actual26.jsonl'
for r in read(rel):
 if r['decision']=='accept_edited_body_candidate':add(r,r['body_raw'],r['body_raw_sha256'],rel,'legacy edited; root independent fulltext review')
assert len(selected)==47
r=read('101-150-root-followup1-v4/body0136-hat-seq129.candidate.jsonl')[0];rel='hat-followup-independent-essay-scale-v1/review.actual1.jsonl';v=read(rel)[0];assert v['body_review_pass'] and v['body_sha256']==r['body_raw_sha256'] and v['parent_document_id']==r['parent_document_id'];add(r,r['body_raw'],r['body_raw_sha256'],rel,'root followup; essay independent body review; metadata-only v4 same body')
rel='101-200-last50-root-review-v1/reviews.actual50.jsonl'
for r in read(rel):
 if r['decision'] in ('accept','accept_original_candidate'):add(r,r['body_raw'],r['body_raw_sha256'],rel,'teacher original; root fulltext review')
assert len(selected)==58
rel='101-200-last35-legacy-independent-v1/reviews.actual35.jsonl'
for r in read(rel):
 if r['edited_overall_verdict']=='accept':
  assert r['independent_semantic_review_pass'];add(r,r['reviewed_edited_body'],r['reviewed_body_sha256'],rel,'root edited; legacy independent fulltext review')
assert len(selected)==89
rel='101-200-last35-legacy-independent-v1/followup4-v3.reviews.actual4.jsonl'
for r in read(rel):
 assert r['independent_semantic_review_pass'] and r['edited_content_verdict']=='accept';x=r['source_candidate'];assert x['parent_document_id']==r['parent_document_id'];add(r,x['body_raw'],r['latest_body_sha256'],rel,'root followup v3; legacy independent fulltext review')
assert len(selected)==93 and len({x['body_raw_sha256'] for x in selected.values()})==93
excluded=sorted(set(original)-set(selected));assert len(excluded)==7
D=B/'second100-body-content-reviewed93-v1';D.mkdir();p=D/'parents.actual93.content-reviewed.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in sorted(selected.values(),key=lambda x:x['sequence'])),encoding='utf-8');summary=dict(source_request_parents=100,content_reviewed_parent_versions=93,excluded_parent_ids=excluded,grades=dict(collections.Counter(x['grade'] for x in selected.values())),genres=dict(collections.Counter(x['genre'] for x in selected.values())),raw_body_characters=sum(len(x['body_raw']) for x in selected.values()),derived_body_characters=sum(len(x['derived_single_paragraph_body']) for x in selected.values()),sha256=H(p.read_bytes()),source_sha256=sources,formal_training_ready=0,qualified_independent_work_count=None,exposure_frozen=False);(D/'manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in summary.items() if k!='source_sha256'},ensure_ascii=False))
