"""Freeze explicit full-text review decisions, independently verify actual edits."""
from pathlib import Path
import json,hashlib,difflib
from datetime import datetime
ROOT=Path(__file__).resolve().parents[4];OUT=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
objsha=lambda x:sha(canon(x).encode())
read=lambda p:[json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s]
src=ROOT/'data/balanced-writing-v1/body-batch-v8/qwen35-first12-root-review-v1/edits.actual6.candidate.jsonl'
assert sha(src.read_bytes())=='1a960c940ed9f19057c4f96f72198d8e92832856a560c24e26f5d4cdc0c4b125'
actual=ROOT/'out/balanced-course-training-20261203/teacher-service-v4-qwen35-calibration/writing176-prefix12-v1/full-review.input.jsonl'
raw=actual.parent/'raw.prefix12.jsonl'
assert sha(actual.read_bytes())=='e012108d65f0414f44fb1872386e820cce1b5180962666ed6d5d6f3017b2e0fb'
assert sha(raw.read_bytes())=='160e0feed8d1840bab58bade836e29a362c0d603cc791f6092f938fd1e873e73'
inputs={x['job']['id']:x for x in read(actual)};raws={x['job_id']:x for x in read(raw)}
policy=ROOT/'data/balanced-writing-v1/scope-v2/contract.json'
assert sha(policy.read_bytes())=='9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd'
authored={
 'body-v8-plain-0130':('accept','铅笔色块与纸上笔迹材料统一，画与纸条最后都在桌上；不同观察相互分享的具体行动和自然收束成立。笔迹还清晰时略生硬，不构成实质语病；阳光拉长树、线条与流动文字按文学表述理解。',['原本只是几团深浅不一的铅笔色块','你把纸条展开，放在画纸旁。两张纸并排放在课桌中央']),
 'body-v8-plain-0118':('minor_edit','返还方向与暗号仅唤起注意的意义已修正，但新增指物动作指他桌上的笔，紧接却从桌肚里拿出同一次归还的笔，位置仍不一致。只需统一这两处位置，不必重写剧情。明确这是新合成动作修订，未追认原稿正确。',['我指指他桌上的笔，再摊开手心','他迅速从桌肚里拿出笔递给我']),
 'body-v8-plain-0163':('accept','纸上墨团仍保留，在旁边空白处重画后，末段把刚画错的叶子夸有性格有依托。相互调色请教、笑对失误展现奶奶性格。红色混蓝变柔和为本次主观颜色感受，不当精确通用色学知识。开头重复标题只标格式待处理。',['她在旁边的空白处又小心翼翼地勾勒了一片叶子','连刚才画错的叶子也被她夸成了“最有性格的一片”']),
 'body-v8-plain-0166':('accept','新增老师先提醒指导、纸口靠近等待小虫自行爬上，避免笔尖顶虫；跟老师到草丛释放，关心生命的写人主线完整。重新融入泥土/回家找妈妈及挺拔为文学或角色表达，不假称普遍昆虫知识。林浩作为虚构人物核640名字零交集。',['老师走过来，先提醒大家不要直接碰小虫','把纸口贴近甲虫前方，等它自己慢慢爬到纸上','林浩跟着老师走到室外']),
 'body-v8-plain-0112':('accept','水壶改为用过的，搭配成立；母亲整理绿萝、父亲读书、我画画和一起挪阴凉处构成普通陪伴。换位置后椅子移动可作日常省略，不额外要求逐步搬椅说明；麻雀看画为人物拟人话语。开头重复标题只标格式待处理。',['顺手把刚用过的水壶放在桌角','我收起画纸，跟着他们走到阳台深处的阴影里']),
 'body-v8-plain-0052':('accept','明确收拢的是随旗面变化的影形，旗杆影仍斜映地面，消除风停即旗杆影缩短的歧义。旗绳细语、云被扯开等允许写景文学表达；没有从未给的旗杆高度和篮球架距离机械推断必不可能。',['旗面的影子随之收拢，旗杆的影子仍斜映在地上。'])}
names=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities']
markers=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
keys=['topic_alignment','age_appropriate','perspective_consistent','causal_coherence','numbers_consistent','complete_ending','no_repetition','language_correct','facts_constraints','privacy_safe','genre_appropriate']
rows=read(src);assert len(rows)==len(authored)==6
results=[];audits=[];now=datetime.now().astimezone().isoformat(timespec='seconds')
for r in rows:
 p=r['parent_document_id'];a=inputs[p];j=a['job'];rr=raws[p];old=r['source_raw'];new=r['edited_body_raw']
 assert a['body_raw']==rr['raw_text']==old and a['raw']==rr
 assert objsha(j)==rr['job_sha256'] and objsha({'system':j['system'],'prompt':j['prompt']})==rr['input_sha256']
 assert sha(old.encode())==r['source_raw_sha256'] and sha(new.encode())==r['edited_body_sha256']
 assert r['grade']==j['metadata']['grade'] and r['genre']==j['metadata']['genre']
 replay=old
 for op in r['operations']:
  assert sha(replay.encode())==op['before_intermediate_sha256']
  l,z=op['start'],op['end'];assert replay[l:z]==op['before'];replay=replay[:l]+op['after']+replay[z:]
  assert sha(replay.encode())==op['after_intermediate_sha256']
 assert replay==new
 assert not any(x in new for x in markers) and not any(n in new for n in names)
 decision,reason,quotes=authored[p];literal=[]
 for quote in quotes:
  at=new.index(quote);literal.append({'quote':quote,'start':at,'end':at+len(quote)})
 rubric={k:not(decision=='minor_edit' and k in ['causal_coherence','facts_constraints']) for k in keys}
 result={'document_id':p+'-qwen35-root-edit-v1','parent_document_id':p,'original_work_id':p,'title':r['title'],'grade':r['grade'],'grade_basis':'actual source writing/reading target; not narrator age','requested_genre':r['genre'],'actual_genre':r['genre'],'artifact_scope':'完整叙事/描写习作','fragment_only':False,'complete_for_declared_scope':True,'decision':decision,'body_review_pass':decision=='accept','body_sha256':r['edited_body_sha256'],'body_sha_policy':'exact edited_body_raw UTF8, including original paragraphs and any repeated title; not teacher original','flattened_body_sha256':sha(''.join(new.split()).encode()),'source_body_raw_sha256':r['source_raw_sha256'],'candidate_source_file':str(src.relative_to(ROOT)),'candidate_source_file_sha256':sha(src.read_bytes()),'candidate_source_row_sha256':objsha(r),'actual_full_review_input_sha256':sha(actual.read_bytes()),'actual_input_row_sha256':objsha(a),'original_raw_snapshot_sha256':sha(raw.read_bytes()),'original_raw_row_sha256':objsha(rr),'job_sha256':rr['job_sha256'],'input_sha256':rr['input_sha256'],'scope_policy_sha256':sha(policy.read_bytes()),'reviewed_full_source_and_edited_body':True,'reviewed_full_actual_prompt':True,'reviewed_all_edit_operations':True,'root_original12_decisions_not_read':True,'rubric':rubric,'reason':reason,'literal_evidence':literal,'issues':[] if decision=='accept' else [{'key':'state_consistency','reason':reason,'literal_evidence':literal}],'edit_classification':'explicit synthetic local editorial revision; not unchanged original pass','additional_actions_authored_by_editor':p in ['body-v8-plain-0118','body-v8-plain-0166'],'reviewer':'Codex /root/essay_scale AI, independent of root editor and Qwen3.5 generator; authored source cards; not blind/human/expert certification','independent_of_editor':True,'independent_of_teacher':True,'reviewed_at':now,'new_parent_increment':0,'query_review_status':'pending; no queries in this six-body review','original_paragraphs_preserved':True,'repeated_title_prefix':new.startswith(r['title']+'\n'),'student_single_paragraph_conversion':'pending separate export guard','student_go_stop_observed':False,'teacher_original_finish_reason':rr['finish_reason'],'teacher_original_stop_token_id':rr.get('observed_stop_token_id'),'plot_independence':'pending across corpus','split':'pending final course freeze; source jobs selected for construction','training_ready':False,'deployment':False}
 results.append(result)
 audits.append({'parent_document_id':p,'source_body_sha_verified':True,'actual_source_raw_and_job_verified':True,'whole_job_and_input_sha_verified':True,'edited_body_sha256':r['edited_body_sha256'],'all_step_bounds_and_before_after_sha_verified':True,'edit_steps':len(r['operations']),'actual_character_diff':[{'tag':t,'before_start':l,'before_end':z,'after_start':c,'after_end':e,'before':old[l:z],'after':new[c:e]} for t,l,z,c,e in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes() if t!='equal'],'literal_evidence_verified':len(literal),'six_markers':0,'heldout_names':0,'mechanical_checks_are_not_semantic_approval':True})
outputs={}
for name,rs in [('reviews.actual6.jsonl',results),('integrity-audit.actual6.jsonl',audits)]:
 with (OUT/name).open('x',encoding='utf8',newline='\n') as f:
  for x in rs:f.write(canon(x)+'\n')
 outputs[name]=sha((OUT/name).read_bytes())
summary={'finished_at':now,'actual_edited_bodies_reviewed':6,'accept':5,'minor_edit':1,'reject':0,'minor_parent':'body-v8-plain-0118','accepted_complete_G4_works':5,'new_parent_increment':0,'candidate_file_sha256':sha(src.read_bytes()),'scope_policy_sha256':sha(policy.read_bytes()),'actual_original_and_edited_characters':{'before':sum(len(x['source_raw']) for x in rows),'after':sum(len(x['edited_body_raw']) for x in rows)},'root_original12_review_not_used':True,'outputs':outputs,'review_script_sha256':sha(Path(__file__).read_bytes()),'training_ready':False,'deployment':False}
with (OUT/'summary.json').open('x',encoding='utf8') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False,indent=2))
