"""Independent AI review of five explicit edits and one original direct document."""
from pathlib import Path
from datetime import datetime
import json,hashlib,difflib
ROOT=Path(__file__).resolve().parents[4];OUT=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'));objsha=lambda x:sha(canon(x).encode())
read=lambda p:[json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s]
src=ROOT/'data/balanced-writing-v1/body-batch-v9/practical6-root-editor-v1/edits.actual5.candidate.jsonl'
assert sha(src.read_bytes())=='4ea1fd7068919bb50b73351d3c12dcbe6cbf75cf2db82cc939a945c81099e904'
evidence=ROOT/'out/balanced-course-training-20261203/teacher-service-v5-omp1-control/v9-practical6-completed-evidence-v1'
rawfile=evidence/'0006_v9_practical6_direct.raw.jsonl';jobfile=evidence/'jobs.jsonl'
assert sha(rawfile.read_bytes())=='aace92a2ac5d2a3e1d39ce9b5d552bcfdf9b3825c5b977158f2dada8a5db1502'
assert sha(jobfile.read_bytes())=='e1e4bfe1102b75a2e80edaabf8e851ff57ce4bc529ac8c8a0a2c470ebb58f0c2'
raws={x['job_id']:x for x in read(rawfile)};jobs={x['id']:x for x in read(jobfile)}
edited=read(src);assert len(edited)==5 and len(raws)==len(jobs)==6
notes={
 'body-v9-plain-0010':('留言条直接对妈妈说话，去向为与爸爸在楼下花园散步，晚饭前回来为计划，拼图已在书桌为已做，署名孩子及六月二日均按题设。没有先叙述写留言的过程。',['妈妈：','我和爸爸到楼下小花园散步了。晚饭前我们一起回来。拼图已经放在书桌上了。','孩子\n六月二日']),
 'body-v9-plain-0023':('删除无来源的李老师、张小明和班号后，称呼班主任老师、请假事由半天、六月十日上午与下午返校及署名学生/六月九日均完整。未来保证属请假者承诺，不是假称老师批准。',['尊敬的班主任老师：','六月十日的上午，我要随爸爸妈妈外出办事','恳请您批准我的请假申请。','学生\n六月九日']),
 'body-v9-plain-0040':('不再伪称事先商量达成，直接提出共同遵守的游戏约定。已有格线、轮流、一人走完再换、有人经过先停及争议问老师均清楚，署名日期有据。',['请一起遵守下面的约定：','如果有同学从旁边经过，我们要先停下来','游戏小组\n九月六日']),
 'body-v9-plain-0080':('收信人为社区手工坊老师，邀请十月十二日15点到本班教室讲15分钟剪纸故事，先回复是否方便；删除无据班号/全班兴趣/听说传闻，署名班级手工小组/九月二十日。没有把邀请变成已接受。',['社区手工坊的老师：','十月十二日下午三点','给我们讲十五分钟关于剪纸的小故事','告诉我们是否可以。','班级手工小组\n九月二十日']),
 'body-v9-plain-0060':('当前正文明确回顾这学期已举手问出问题，与题定事件吻合；下学期每周整理书桌仍为计划，允许慢慢来。该段为root据既定虚构情境重新写作，标synthetic_rewrite，未把原教师放手没问追认通过。正文明确四年级自己给未来五年级写信，时间关系本身一致，不因metadata自动推人物年龄。',['我举起手，把自己的问题说了出来。','我想从下学期开始，每周整理一次自己的书桌。','现在的我\n七月五日']),
 'body-v9-plain-0100':('感谢观察模型、说明低处牌被排队人群挡住、建议试放可移动副本并询问意见，文书语气成立；去无据2023年，放在低处搭配正确。上周、历史模型、家乡等是成文增加的合理虚构细节，只能用于明示虚构示例/给定情境的最终问题，不充作真实用户经历。',['放在低处的说明牌很容易被前排的人群挡住','是否可以先准备一张可移动的说明牌副本','期待听到你们的回复。','参观学生\n十一月八日'])}
keys=['topic_alignment','age_appropriate','perspective_consistent','causal_coherence','numbers_consistent','complete_ending','no_repetition','language_correct','facts_constraints','privacy_safe','genre_appropriate']
names=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities'];markers=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
results=[];audits=[];now=datetime.now().astimezone().isoformat(timespec='seconds')
for parent in ['body-v9-plain-0010']+[x['parent_document_id'] for x in edited]:
 j=jobs[parent];rr=raws[parent];c=next((x for x in edited if x['parent_document_id']==parent),None);old=rr['raw_text'];new=c['edited_body_raw'] if c else old
 assert objsha(j)==rr['job_sha256'] and objsha({'system':j['system'],'prompt':j['prompt']})==rr['input_sha256']
 diff=[]
 if c:
  assert c['source_job']==j and c['source_raw']==old and sha(old.encode())==c['source_raw_body_sha256']
  assert sha(new.encode())==c['edited_body_sha256']
  diff=[{'kind':t,'before_start':a,'before_end':b,'after_start':z,'after_end':e,'before':old[a:b],'after':new[z:e]} for t,a,b,z,e in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes() if t!='equal']
  assert diff==c['character_diff']
  rebuilt=[];at=0
  for op in diff:
   assert old[op['before_start']:op['before_end']]==op['before'];rebuilt.extend([old[at:op['before_start']],op['after']]);at=op['before_end']
  rebuilt.append(old[at:]);assert ''.join(rebuilt)==new
 assert not any(n in new for n in names) and not any(m in new for m in markers)
 reason,quotes=notes[parent];literal=[{'quote':q,'start':new.index(q),'end':new.index(q)+len(q)} for q in quotes]
 result={'document_id':parent+('-practical-root-edit-v1' if c else '-practical-direct-original'),'parent_document_id':parent,'original_work_id':parent,'title':j['metadata']['title'],'grade':j['metadata']['grade'],'grade_basis':'source reading/writing target, not presumed age of real user','genre':'应用文','actual_genre':'应用文','artifact_scope':'完整实用文书','decision':'accept','body_review_pass':True,'body_raw':new,'body_sha256':sha(new.encode()),'body_sha_policy':'exact selected document UTF8 including appropriate title and paragraphs','flattened_body_sha256':sha(''.join(new.split()).encode()),'source_body_raw_sha256':sha(old.encode()),'source_candidate_file_sha256':sha(src.read_bytes()) if c else None,'source_candidate_row_sha256':objsha(c) if c else None,'source_raw_file_sha256':sha(rawfile.read_bytes()),'source_raw_row_sha256':objsha(rr),'source_jobs_file_sha256':sha(jobfile.read_bytes()),'source_job_sha256':rr['job_sha256'],'source_input_sha256':rr['input_sha256'],'source_card_id':j['metadata']['source_card_id'],'source_card_sha256':j['metadata']['source_card_sha256'],'scope_policy_sha256':j['metadata']['scope_policy_sha256'],'source_brief':j['metadata']['content_brief'],'rubric':{k:True for k in keys},'reason':reason,'literal_evidence':literal,'reviewed_full_original_and_selected_body':True,'reviewed_full_actual_job_and_source_brief':True,'complete_actual_diff_recomputed':True,'selected_version':'explicit editorial revision' if c else 'teacher direct original unchanged','synthetic_rewrite_of_given_situation':c['synthetic_rewrite_of_given_situation'] if c else False,'original_teacher_body_retroactively_approved':False if c else True,'reviewer':'Codex /root/essay_scale AI independent of root prose editor and Qwen3.5 generator; authored source cards, not blind/human/expert certification','independent_of_prose_editor':True,'independent_of_teacher':True,'reviewed_at':now,'final_natural_query_status':'pending independent review; must explicitly request fictional example or provide facts, not infer real user name/date/event','required_final_query_mode':['explicit_fictional_example','given_information_drafting'],'query_review_pass':False,'current_raw_paragraphs_preserved':True,'student_single_paragraph_conversion':'pending separate Go export review; document title and addressee are legitimate content','student_go_stop_observed':False,'teacher_original_finish_reason':rr['finish_reason'],'teacher_original_stop_token_id':rr.get('observed_stop_token_id'),'split':'pending final split/group freeze','cross_corpus_plot_independence':'not proven by source card or parent ID','new_parent_increment':0,'training_ready':False,'deployment':False}
 results.append(result);audits.append({'parent_document_id':parent,'body_sha256':result['body_sha256'],'actual_job_input_double_hash_verified':True,'raw_body_matches_actual_teacher_receipt':True,'edited_actual_diff_and_reconstruction_verified':bool(c),'unchanged_teacher_original':not bool(c),'literal_evidence_verified':len(literal),'six_markers':0,'heldout_names':0,'mechanical_integrity_is_not_semantic_verdict':True})
outputs={}
for name,rs in [('reviews.actual6.jsonl',results),('integrity-audit.actual6.jsonl',audits)]:
 with (OUT/name).open('x',encoding='utf8',newline='\n') as f:
  for r in rs:f.write(canon(r)+'\n')
 outputs[name]=sha((OUT/name).read_bytes())
summary={'finished_at':now,'fulltext_reviewed':6,'selected_edited_bodies':5,'selected_original_bodies':1,'accepted_current_bodies':6,'minor':0,'reject':0,'original_teacher_direct_pass_claimed':1,'accepted_explicit_synthetic_rewrite':1,'grade_counts':{g:1 for g in range(1,7)},'all_actual_scope':'完整实用文书','new_parent_increment':0,'final_query_approvals':0,'actual_G4_G6_long_compositions_added':0,'source_candidate_sha256':sha(src.read_bytes()),'outputs':outputs,'script_sha256':sha(Path(__file__).read_bytes()),'training_ready':False,'deployment':False}
with (OUT/'summary.json').open('x',encoding='utf8') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False,indent=2))
