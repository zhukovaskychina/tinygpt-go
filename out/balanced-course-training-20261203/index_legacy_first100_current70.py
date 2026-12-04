import json,pathlib,hashlib
B=pathlib.Path('data/balanced-writing-v1/legacy-lines011-110-local-editor-v1');H=lambda s:hashlib.sha256(s.encode()).hexdigest();F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();read=lambda p:[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
selected={}
for fn in ['first20.candidates.local-only.jsonl','lines031-050.candidates.local-only.jsonl','lines051-070.candidates.local-only.jsonl','lines071-090.candidates.local-only.jsonl','lines091-110.candidates.local-only.jsonl','first20.followup2-v2.candidates.local-only.jsonl','remaining80.followup4-v2.candidates.local-only.jsonl','root-line028-followup1-v4/body-line028.local-only.candidate.jsonl']:
 p=B/fn
 for i,x in enumerate(read(p),1):selected[x['upload_source_line_one_based']]=(p,i,x)
assert len(selected)==70
approvals={}
for fn in ['root-first20-candidates-independent-v1/reviews.actual14.local-only.jsonl','root-lines031-050-independent-v1/reviews.actual15.local-only.jsonl','root-lines051-070-independent-v1/reviews.actual16.local-only.jsonl','root-lines071-110-independent-v1/reviews.actual25.local-only.jsonl']:
 p=B/fn
 for i,r in enumerate(read(p),1):
  k=r.get('upload_source_line_one_based',r.get('source_line'));assert k not in approvals;approvals[k]=(p,i,r)
assert len(approvals)==70
p=B/'line028-root-followup-review.local-only.jsonl';approvals[28]=(p,1,read(p)[0]);out=[]
for k,(p,i,x) in sorted(selected.items()):
 rp,ri,r=approvals[k];assert H(x['body_raw'])==x['body_raw_sha256']==r.get('reviewed_body_sha256',r.get('body_raw_sha256',r.get('current_body_sha256'))),(k,p,rp)
 assert x['local_only'] and x['not_for_gpu_or_external_upload'] and not x['training_ready']
 out.append(dict(source_line=k,parent_document_id=x['parent_document_id'],source_grade=x['source_grade'],selected_file=str(p),selected_file_sha256=F(p),selected_line=i,body_raw_sha256=x['body_raw_sha256'],original_body_sha256=x['original_body_sha256'],faithful_copyedit_approval_file=str(rp),faithful_copyedit_approval_sha256=F(rp),approval_line=ri,approval_row_canonical_sha256=H(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':'))),approval_scope='faithful copyedit only; not final course suitability or natural question approval',editor_of_prior_version_reviewed_root_followup=(k==28),local_only=True,not_for_gpu_or_external_upload=True,course_content_pass=None,natural_question_pass=None,privacy_and_license_gate=None,plot_independence_gate=None,global_split_gate=None,student_codec_gate=None,training_ready=False,deployment=False,new_parent_count=0))
D=B/'current70-local-copyedit-approved-index-v1';D.mkdir();p=D/'parents.actual70.local-only.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8');print(F(p));(D/'manifest.json').write_text(json.dumps(dict(original_source_documents=100,current_copyedit_candidates=70,original_quarantines_not_approved=30,sha256=F(p),formal_training_ready=0,total_legacy1939_review_not_complete=True),indent=2),encoding='utf-8')
