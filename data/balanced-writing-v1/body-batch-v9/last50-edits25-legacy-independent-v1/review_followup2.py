import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
OUT=Path(__file__).resolve().parent
src=ROOT/'data/balanced-writing-v1/body-batch-v9/last50-root-editor-followup2-v2/edits.actual2.candidate.jsonl'
prior=ROOT/'data/balanced-writing-v1/body-batch-v9/last50-root-editor-v1/edits.actual25.candidate.jsonl'
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
assert sha(src.read_bytes())=='b3a610c6dfcad6b5e2336eba55951faaba85943688ceee33c0d67066d2a2dd7a'
assert sha(prior.read_bytes())=='355ca22d51738f98038bbf4f43763dfaa99114db96fca22dfea2a895740b8847'
old={x['sequence']:x for x in map(json.loads,prior.read_text(encoding='utf-8').splitlines())}
reviews={x['sequence']:x for x in map(json.loads,(OUT/'reviews.actual25.jsonl').read_text(encoding='utf-8').splitlines())}
notes={64:('我伸手摸了摸栏杆，上面还残留着白日里的余温。','已移除冰凉形容，温感表达清楚；不意味着冰凉触感与相对余热物理上绝不能共存。全文护栏内近岸观察、远处声灯靠近、共同望对岸、船靠岸连续。舞台式光海、沉睡蛇和两岸之间为写景修辞。'),91:('连当时的照片也不知收去了哪里','失去照片去向已表达清楚，外婆称谓、剪留一角、暂存铅笔盒、余纸垫净桌做手工并谈活动保持自洽；末段安静可为谈话后片刻，不造有声无声硬冲突。')}
result=[]
for e in map(json.loads,src.read_text(encoding='utf-8').splitlines()):
    seq=e['sequence']; o=old[seq]; r=reviews[seq]
    assert seq in notes and r['edited_content_verdict']=='minor_revision'
    assert e['parent_document_id']==o['parent_document_id'] and e['grade']==o['grade'] and e['genre']==o['genre'] and e['artifact_scope']==o['artifact_scope']
    assert e['source_body_raw']==o['source_body_raw'] and e['operations']==o['operations']
    cur=e['source_body_raw']
    for op in e['operations']:
        assert sha(cur.encode())==op['before_sha256'] and cur.count(op['old'])==op['count']
        cur=cur.replace(op['old'],op['new']); assert sha(cur.encode())==op['after_sha256']
    assert cur==o['body_raw'] and sha(cur.encode())==e['prior_candidate_body_sha256']
    for op in e['operations_from_prior']:
        assert cur.count(op['old'])==op['count'];cur=cur.replace(op['old'],op['new'])
    assert cur==e['body_raw'] and sha(cur.encode())==e['body_raw_sha256']
    quote,note=notes[seq]; assert quote in cur
    result.append({'sequence':seq,'parent_document_id':e['parent_document_id'],'grade':e['grade'],'genre':e['genre'],'artifact_scope':e['artifact_scope'],'reviewer':'legacy_review AI; independent from root editor; not human review','input_sha256':sha(src.read_bytes()),'input_row_sha256':sha(canon(e).encode()),'source_job_sha256':r['source_job_sha256'],'original_body_sha256':e['source_body_sha256'],'prior_candidate_body_sha256':e['prior_candidate_body_sha256'],'reviewed_body_sha256':e['body_raw_sha256'],'source_card':e['source_card'],'source_job':r['source_job'],'source_candidate':e,'original_and_latest_fulltext_read':True,'all_original_operations_and_followup_replayed':True,'edited_content_verdict':'accept','literal_evidence':quote,'reason':note,'prior_other_findings_rechecked':True,'prior_source_card_notes_still_apply':r['source_card_compliance_note'],'reviewer_edited':False,'independent_semantic_review_pass':True,'training_ready':False,'deployment':False,'new_independent_work_count':0})
assert len(result)==2
p=OUT/'followup2-v2.reviews.actual2.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
    for r in result:f.write(canon(r)+'\n')
print('followup2_receipt_sha256',sha(p.read_bytes()))
print('latest_selection = initial23 accept + followup2 accept; 25 same parents, not 27 works; training_ready=false')
