"""Freeze selected content-reviewed versions, not a training release."""
import collections
import hashlib
import json
from pathlib import Path

base=Path('data/balanced-writing-v1/body-batch-v9')
dst=base/'body-content-reviewed93-v3';dst.mkdir(exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
sources={}
def read(rel):
    p=base/rel;sources[str(p)]=sha(p.read_bytes())
    return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
original={r['job']['id']:r for r in read('first100-full-review-input-v1/all100.full-review.input.jsonl')}
selected={}
def add(r,body,digest,receipt,kind):
    parent=r['parent_document_id'];assert parent in original and parent not in selected
    assert sha(body.encode())==digest
    m=original[parent]['job']['metadata']
    assert r['grade']==m['grade']
    flat=''.join(s.strip() for s in body.splitlines() if s.strip())
    assert not any(t in body for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
    selected[parent]=dict(parent_document_id=parent,original_work_id=parent,title=r.get('title',m['title']),grade=m['grade'],genre=m['genre'],artifact_scope=m['artifact_scope'],source_card_brief=m['content_brief'],selected_version=kind,body_raw=body,body_raw_sha256=digest,derived_single_paragraph_body=flat,derived_single_paragraph_sha256=sha(flat.encode()),body_content_review_pass=True,content_approval_receipt=receipt,source_job_sha256=original[parent]['raw']['job_sha256'],query_review_pass=False,source_card_all_details_pass=r.get('source_card_all_details_pass'),split='pending final group split freeze',global_near_duplicate_review_pass=False,independent_plot_certified=False,go_final_encoder_verified=False,student_stop_verified=False,training_ready=False,deployment=False)

rel='nonapplication-first44-legacy-independent-v1/original-reviews.actual44.jsonl'
for r in read(rel):
    if r['decision']=='accept':add(r,r['body_raw'],r['body_raw_sha256'],rel,'teacher original; independently read')
rel='nonapplication-edited15-root-independent-v1/reviews.actual15.jsonl'
for r in read(rel):
    assert r['decision']=='accept_edited_body_candidate'
    add(r,r['body_raw'],r['body_raw_sha256'],rel,'legacy explicit edit; root independent full-text review')
rel='practical6-independent-essay-scale-v1/reviews.actual6.jsonl'
for r in read(rel):
    assert r['decision']=='accept' and r['body_review_pass']
    add(r,r['body_raw'],r['body_sha256'],rel,r['selected_version'])
for rel in ('last50-root-independent-v1/original-reviews.sequence051-075.jsonl','last50-root-independent-v1/original-reviews.sequence076-100.jsonl'):
    for r in read(rel):
        if r['decision'] in ('accept','accept_original_candidate'):
            assert r['full_body_and_source_card_read']
            add(r,r['body_raw'],r['body_raw_sha256'],rel,'teacher original; root full-text review')
rel='last50-edits25-legacy-independent-v1/reviews.actual25.jsonl'
for r in read(rel):
    if r['edited_content_verdict']=='accept':
        assert r['independent_semantic_review_pass']
        add(r,r['reviewed_edited_body'],r['reviewed_edited_body_sha256'],rel,'root explicit edit; legacy independent full-text review')
rel='last50-edits25-legacy-independent-v1/followup2-v2.reviews.actual2.jsonl'
for r in read(rel):
    assert r['edited_content_verdict']=='accept' and r['independent_semantic_review_pass']
    assert r['source_candidate']['body_raw_sha256']==r['reviewed_body_sha256']
    add(r,r['source_candidate']['body_raw'],r['reviewed_body_sha256'],rel,'root followup v2; legacy independent full-text review')
assert len(selected)==93
assert len({r['body_raw_sha256'] for r in selected.values()})==93
excluded=sorted(set(original)-set(selected));assert len(excluded)==7
p=dst/'parents.actual93.content-reviewed.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
    for parent,r in sorted(selected.items()):f.write(json.dumps(r,ensure_ascii=False)+'\n')
summary=dict(source_request_parents=100,content_reviewed_parent_versions=93,excluded_parent_ids=excluded,grades=dict(collections.Counter(r['grade'] for r in selected.values())),genres=dict(collections.Counter(r['genre'] for r in selected.values())),scopes=dict(collections.Counter(r['artifact_scope'] for r in selected.values())),raw_body_characters=sum(len(r['body_raw']) for r in selected.values()),derived_body_characters=sum(len(r['derived_single_paragraph_body']) for r in selected.values()),six_task_marker_count_in_selected_body=0,formal_training_ready=0,qualified_independent_work_count=None,exposure_frozen=False,sha256=sha(p.read_bytes()),source_sha256=sources,all_original_files_unchanged=True)
(dst/'manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in summary.items() if k!='source_sha256'},ensure_ascii=False))
