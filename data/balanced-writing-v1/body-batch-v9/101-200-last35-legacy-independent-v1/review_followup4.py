import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
OUT=Path(__file__).resolve().parent
SRC=ROOT/'data/balanced-writing-v1/body-batch-v9/101-200-last50-root-editor-followup4-v3/edits.actual4.candidate.jsonl'
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
assert sha(SRC.read_bytes())=='feea2d0d7a4b68d489cf248368699769802bff91136e87dc8c9cca6293fdad42'
prior={r['sequence']:r for r in map(json.loads,(OUT/'reviews.actual35.jsonl').read_text(encoding='utf-8').splitlines())}
notes={
179:('板子上画着整齐的方格，每一条格线都清清楚楚','完整板上的格线与移动字卡对应，拼句、归卡和未知问家人连贯。仅消除措辞歧义，不宣称原来裁成网格物理不可能。'),
186:('同伴歪着头','重复称呼已修，三声音盲听、剪短、原创旁白、班级自留分享全文重读未发现新增明确状态矛盾。图书馆清晨仍是想象，不认成录音来源事实。'),
194:('他先把音量调小一格','第一次先调小、仍大再调小，现在与源操作意图明确一致；无需未知旋钮方向假设。教师许可、突兀音量先减再确认、演后许可与大家收线保持。灯下黑板为人物低调夸张，不作光学结论。'),
198:('小主人踮着脚尖','关系称呼替小云，保持第三人称小主人与她一致；担心/遗憾区分、纸留桌待回看、只带今日用品出门均连贯。没有宣称真实焦虑一句话治愈。'),
}
def replay(body,ops):
 for o in ops:
  assert sha(body.encode())==o['before_sha256'] and body.count(o['old'])==o['count']
  body=body.replace(o['old'],o['new']);assert sha(body.encode())==o['after_sha256']
 return body
rows=[]
for e in map(json.loads,SRC.read_text(encoding='utf-8').splitlines()):
 seq=e['sequence'];p=prior[seq];assert seq in notes and p['issues']
 assert e['parent_document_id']==p['parent_document_id'] and e['grade']==p['grade'] and e['genre']==p['genre'] and e['artifact_scope']==p['artifact_scope']
 assert e['source_body_raw']==p['original_body'] and e['prior_candidate_body_raw']==p['reviewed_edited_body']
 assert sha(e['source_body_raw'].encode())==e['source_body_sha256']==p['original_body_sha256']
 assert e['prior_candidate_body_sha256']==p['reviewed_body_sha256']
 assert replay(e['source_body_raw'],e['prior_root_operations'])==e['prior_candidate_body_raw']
 assert replay(e['prior_candidate_body_raw'],e['followup_operations'])==e['body_raw']
 assert e['full_original_to_current_operations']==e['prior_root_operations']+e['followup_operations']
 assert replay(e['source_body_raw'],e['full_original_to_current_operations'])==e['body_raw']
 assert sha(e['body_raw'].encode())==e['body_raw_sha256']
 quote,why=notes[seq];assert quote in e['body_raw']
 rows.append({'sequence':seq,'parent_document_id':e['parent_document_id'],'grade':e['grade'],'genre':e['genre'],'artifact_scope':e['artifact_scope'],'reviewer':'legacy_review AI independent from root editor; not human expert','source_candidate_file_sha256':sha(SRC.read_bytes()),'source_candidate_row_sha256':sha(canon(e).encode()),'source_job':p['source_job'],'source_job_sha256':p['source_job_sha256'],'actual_source_model_input_sha256':p['actual_model_input_sha256'],'original_body_sha256':e['source_body_sha256'],'prior_candidate_body_sha256':e['prior_candidate_body_sha256'],'latest_body_sha256':e['body_raw_sha256'],'source_candidate':e,'original_prior_latest_card_and_job_fulltext_read':True,'original_to_prior_to_latest_replayed':True,'full_direct_operation_chain_replayed':True,'edited_content_verdict':'accept','edited_overall_verdict':'accept_with_source_variants_recorded','literal_evidence':quote,'reason':why,'prior_source_coverage_note':p['source_card_compliance_note'],'additional_source_coverage_note':'源卡第一人称帮助者改成风铃草帮助第三人称小主人；这是已写明的叙述视角/角色变体，不伪称严格第一人称覆盖，也不是泄露真实人物身份。' if seq==198 else None,'reviewer_is_editor':False,'reviewer_changed_candidate':False,'independent_semantic_review_pass':True,'training_ready':False,'deployment':False,'new_independent_work_count':0})
assert {r['sequence'] for r in rows}==set(notes)
p=OUT/'followup4-v3.reviews.actual4.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
 for r in rows:f.write(canon(r)+'\n')
print('followup4_receipt_sha256',sha(p.read_bytes()))
print('latest=31 initial overall accept +4 latest accept; same35 parents; readyfalse; source coverage notes retained')
