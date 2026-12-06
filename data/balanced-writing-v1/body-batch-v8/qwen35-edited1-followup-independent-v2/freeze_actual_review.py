"""Freeze only the separately reread 0118 follow-up, keeping original six receipts."""
from pathlib import Path
import json,hashlib,difflib
from datetime import datetime
ROOT=Path(__file__).resolve().parents[4];OUT=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
src=ROOT/'data/balanced-writing-v1/body-batch-v8/qwen35-first12-root-local-v2/body0118.candidate.jsonl'
assert sha(src.read_bytes())=='1b960721c5de8fadd4d82ca7ee38468224a3bd732c933bd0003d689efce8c57d'
c=json.loads(src.read_text(encoding='utf8'));old=c['source_body_raw'];new=c['body_raw']
assert sha(old.encode())==c['source_body_sha256'] and sha(new.encode())==c['body_sha256']
original=ROOT/c['source_candidate_file'];assert sha(original.read_bytes())==c['source_candidate_file_sha256']
parent=next(json.loads(x) for x in original.read_text(encoding='utf8').splitlines() if json.loads(x)['parent_document_id']==c['parent_document_id'])
assert parent['edited_body_raw']==old
replay=old
for e in c['edits']:
 assert replay.count(e['before'])==1
 replay=replay.replace(e['before'],e['after'],1)
assert replay==new
prior_path=ROOT/'data/balanced-writing-v1/body-batch-v8/qwen35-edited6-independent-essay-scale-v1/reviews.actual6.jsonl'
assert sha(prior_path.read_bytes())=='01f6e66af2f0ff1f4e997b71e214d8ee3abd44cdbdc4be62ae200eeb70d19d61'
prior=next(json.loads(x) for x in prior_path.read_text(encoding='utf8').splitlines() if json.loads(x)['parent_document_id']==c['parent_document_id'])
assert prior['decision']=='minor_edit' and prior['body_sha256']==c['source_body_sha256']
quotes=['意思是“抬头看我一下”','我想请同桌把借走的那支笔还给我','我指指他桌上的笔，再摊开手心','他迅速从桌上拿起笔递给我']
literal=[{'quote':q,'start':new.index(q),'end':new.index(q)+len(q)} for q in quotes]
names=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities']
assert not any(n in new for n in names) and not any(m in new for m in ['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'])
r={**prior,'document_id':c['parent_document_id']+'-qwen35-root-edit-v2','decision':'accept','body_review_pass':True,'body_sha256':c['body_sha256'],'source_body_raw_sha256':c['source_body_sha256'],'candidate_source_file':str(src.relative_to(ROOT)),'candidate_source_file_sha256':sha(src.read_bytes()),'candidate_source_row_sha256':sha(canon(c).encode()),'prior_review_file_sha256':sha(prior_path.read_bytes()),'prior_review_row_sha256':sha(canon(prior).encode()),'prior_review_decision':'minor_edit','prior_six_frozen_decisions_unchanged':True,'rubric':{k:True for k in prior['rubric']},'reason':'全文重读：暗号只唤起注意，另指桌上笔和摊手表达还笔，借出方我、归还方同桌及桌上拿起位置都已一致。这里只改变同一支笔的取回位置，未新增剧情或把暗号伪称万能命令。保留善意朋友小趣味和原完整习作scope。','literal_evidence':literal,'issues':[],'reviewed_at':datetime.now().astimezone().isoformat(timespec='seconds'),'flattened_body_sha256':sha(''.join(new.split()).encode()),'new_parent_increment':0,'query_review_status':'pending new actual-body query review','actual_followup_edits':c['edits'],'actual_character_diff':[{'tag':t,'before_start':a,'before_end':b,'after_start':z,'after_end':e,'before':old[a:b],'after':new[z:e]} for t,a,b,z,e in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes() if t!='equal']}
with (OUT/'review.actual1.jsonl').open('x',encoding='utf8',newline='\n') as f:f.write(canon(r)+'\n')
summary={'finished_at':r['reviewed_at'],'actual_reread_bodies':1,'decision':'accept','body_sha256':c['body_sha256'],'source_candidate_sha256':sha(src.read_bytes()),'output_review_sha256':sha((OUT/'review.actual1.jsonl').read_bytes()),'original_six_5accept_1minor_unchanged':True,'six_current_versions_accepted_after_followup':6,'new_parent_increment':0,'query_approval':0,'training_ready':False,'deployment':False,'script_sha256':sha(Path(__file__).read_bytes())}
with (OUT/'summary.json').open('x',encoding='utf8') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False,indent=2))
