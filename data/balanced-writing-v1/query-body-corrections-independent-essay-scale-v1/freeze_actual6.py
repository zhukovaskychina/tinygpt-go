"""Third-agent full-body/query matching review, not a fresh approval of old bodies."""
from pathlib import Path
import hashlib,json
from datetime import datetime
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
base=ROOT/'data/balanced-writing-v1/query-body-root-local-corrections-v1';p=base/'queries6.candidate.jsonl';p190=base/'query190.candidate.jsonl'
assert sha(p.read_bytes())=='74d206ddef65b992c80588ad4f1e741a1657f22bbc3030eba3203ffb1c2254ba'
assert sha(p190.read_bytes())=='d57a1f7991815e5122c529f01a14e06f7c89da52a61580da25367510017446d7'
rs=[json.loads(x) for x in p.read_text(encoding='utf8').splitlines() if json.loads(x)['sequence'] in [12,25,40,93,122]]+[json.loads(p190.read_text(encoding='utf8'))]
assert [x['sequence'] for x in rs]==[12,25,40,93,122,190]
oldfile=ROOT/'data/balanced-writing-v1/final-query-authoring337-final-v2/queries.actual337.candidate.jsonl'
assert sha(oldfile.read_bytes())=='d37e623620f2915bf665a5b817a000edddd6cd4083b251841c3a04790cd7fa9c'
old={x['sequence']:x for x in map(json.loads,oldfile.read_text(encoding='utf8').splitlines())}
authored={12:('妈妈让叙述者坐窗边小凳看鸟，未要求妈妈也坐同一凳；主体与实际动作相符。',['妈妈请我坐在靠窗的小凳子上','我们隔着窗看了一会儿']),25:('新标题准确对应调整现有信封口，未强求重新制作另一信封；属于开放写作题，不要求复述全部现有细节。',['决定重新折一下信封口','小心翼翼地调整了信封口的位置']),40:('新问指重新摆放图书，与正文重新排列书籍一致，未再误要求移动书架本体。试排后听反馈已经发生，继续观察仍是计划。',['然后我们在老师的帮助下重新排列了书籍。','并记录了同学们的反馈。']),93:('本子一角的光斑、橡皮旁的短影均有实际文字；没有将本子误说成投影物。',['光斑落在本子一角，橡皮旁的影子短短的。']),122:('开放题仅山间小路，与实景片段一致，去掉正文未出现的转弯要求；明确片段不升级完整作文。',['我们在山脚下沿着蜿蜒的小路向上走。']),190:('新问明确只需招领启事正文；正文交代捡到时地、物品和描述花纹认领办法，匹配此局部任务。未补日期落款，也未认证完整规范启事。',['今天课间在教室门边捡到一只手套','请失主到值日桌描述颜色花纹认领。'])}
names=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities'];markers=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'];out=[]
for c in rs:
 seq=c['sequence'];body=c['body'];query=c['final_query'];assert sha(body.encode())==c['body_sha256'] and sha(query.encode())==c['final_query_sha256']
 assert sha(c['prior_query'].encode())==c['prior_query_sha256'];assert old[seq]['body']==body and old[seq]['grade']==c['grade'] and old[seq]['parent_document_id']==c['parent_document_id']
 assert not any(m in body+query for m in markers) and not any(n in body+query for n in names)
 reason,qs=authored[seq];literal=[{'quote':q,'start':body.index(q),'end':body.index(q)+len(q)} for q in qs]
 if seq!=190:
  original=next(x for x in old[seq]['query_variants'] if x['variant']==c['variant']);assert original['final_query']==c['prior_query']
 source=p190 if seq==190 else p
 out.append({'sequence':seq,'parent_document_id':c['parent_document_id'],'grade':c['grade'],'grade_basis':'source reading/writing target; not narrator age','artifact_scope':c.get('artifact_scope',c.get('source_declared_scope')),'body':body,'body_sha256':c['body_sha256'],'final_query':query,'final_query_sha256':c['final_query_sha256'],'prior_query_sha256':c['prior_query_sha256'],'source_candidate_file':str(source.relative_to(ROOT)),'source_candidate_file_sha256':sha(source.read_bytes()),'source_candidate_row_sha256':sha(canon(c).encode()),'source337_file_sha256':sha(oldfile.read_bytes()),'source337_row_sha256':sha(canon(old[seq]).encode()),'query_decision':'accept','query_review_pass':True,'reviewed_full_body_and_new_query':True,'reason':reason,'literal_body_support':literal,'reviewer':'Codex /root/essay_scale AI, independent of root correction editor and comprehensive_trainer suggested wording; not blind/human/expert certification','authored_older337_prior_queries':True,'authored_current_root_query_correction':False,'comprehensive_trainer_suggestion_or_verdict_read':False,'independent_of_current_query_editor':True,'independent_of_teacher':True,'new_full_body_quality_review_claimed':False,'body_source_not_edited':True,'split':c.get('split',old[seq]['split']),'current_complete_document_certified':False if seq==190 else None,'formal_complete_works_eligible':False if seq==190 else None,'body_characters_including_punctuation':len(body),'scope_not_upgraded_by_query':True,'reviewed_at':datetime.now().astimezone().isoformat(timespec='seconds'),'six_marker_hits':0,'heldout_name_hits':0,'new_independent_works_created':0,'training_ready':False,'deployment':False})
with (OUT/'reviews.actual6.jsonl').open('x',encoding='utf8',newline='\n') as f:
 for x in out:f.write(canon(x)+'\n')
s={'reviewed_at':out[-1]['reviewed_at'],'reviewed_actual_sequences':[x['sequence'] for x in out],'query_accept':6,'minor':0,'reject':0,'query265_not_judged':True,'new_body_approvals':0,'new_independent_works_created':0,'query190_actual_characters':len(rs[-1]['body']),'query190_construction_isolated_preserved':True,'review_file_sha256':sha((OUT/'reviews.actual6.jsonl').read_bytes()),'script_sha256':sha(Path(__file__).read_bytes()),'training_ready':False}
with (OUT/'summary.json').open('x',encoding='utf8') as f:f.write(json.dumps(s,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(s,ensure_ascii=False,indent=2))
