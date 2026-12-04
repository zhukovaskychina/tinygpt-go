from pathlib import Path
from datetime import datetime
from collections import Counter
import hashlib,json,difflib
OUT=Path(__file__).parent
INPUT=Path('data/balanced-writing-v1/body-batch-v8/qwen35-v4-stopped24-review-input-v1/last12.full-review.input.jsonl')
sha=lambda b:hashlib.sha256(b).hexdigest()
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
objsha=lambda v:sha(canonical(v).encode())
assert sha(INPUT.read_bytes())=='5cd6c5adf4818d3904ef7c13918d34bffdb7c51784fd2092f8541fcb30cf9594'
rows=[json.loads(x) for x in INPUT.read_text().splitlines()];assert len(rows)==12
# Manually authored full-text semantic verdicts; no default-accept inference.
notes={
 '0154':('minor_edit','保留旧画比较与弟弟自己指出变化的情节可用，但存放地点前后不一致，且原卡弟弟决定保留变为哥哥提议。',[('causal_coherence','我们把它夹在书里','提议夹书与答应后实际折进侧袋不一致；存放未交代改变。'),('facts_constraints','“那我们把两张都留着吧，”我说','源卡要求弟弟自行决定留两张，原答仍由哥哥提出；逐角色合同比仅主题匹配更窄。')]),
 '0019':('accept','志愿姐姐先陪新来孩子认材料，再让已有经验的我自试；折角歪时点提示而不代做，动作角色和收尾完整。',[]),
 '0085':('minor_edit','前面已拍两张照片，结尾却称没能留下影像；没有拍照的题名也不能由少拍的正文兑现。',[('facts_constraints','第一张是刚开的小雏菊，第二张是爸爸弯腰系鞋带的侧影','已拍前两张，与题名没有拍照及末尾没留下影像冲突。'),('language_correct','只剩最后两张了','红色电量指示不能在无其他说明时直接当剩余照片张数；改为剩一点电，不捏造已耗尽。')]),
 '0088':('minor_edit','先拘谨、各提纸桥想法、轻物测试再放小车、一起收好，基本动作自洽；仅机械标题前缀必须删除。',[('language_correct','跟陌生同龄人合作\n\n','原prompt明确只输出正文，起首重复标题为格式问题。')]),
 '0121':('minor_edit','午餐与家常分享主线可保，但烹饪爆皮秘诀和地域洗手三次未经支持，不作为事实变体默认通过；删除这些主张即可保原家庭交流故事。',[('facts_constraints','蒸之前要在皮上扎几个小孔，不然容易爆开','现实烹饪因果未经本源证据支持；未独立核实具体糯米鸡做法，不能作为正确知识目标。'),('facts_constraints','有的地方吃饭前要洗手三次','把未经支持习惯泛指地域常规，原卡只要求不同家庭做法，不能默认承认该知识。'),('language_correct','一次不一样的小组午餐\n\n','机械标题前缀需删，和内容问题分开。')]),
 '0124':('accept','纸偶命名有表情、同伴建议、自己的比较与选择；不会真实回答说清，纽扣似眨眼是想象；作为命名经历作文可用，但没有完成源卡的一小段原创对话。',[]),
 '0136':('minor_edit','半小时计划转述为原本一小时，确定时间矛盾；后续收材料、隔天继续、背面写两天完整，局部统一初始计划即可。',[('numbers_consistent','原本计划的一小时','前文明确打算半小时，不是同一原计划；需修回半小时。'),('language_correct','一张完成日期不同的拼贴\n\n','机械标题前缀需删。')]),
 '0145':('accept','家人散步坐长椅看晚灯听人声，按约定一起上楼，没有孩子单独深夜游走；感受和动作顺序成立。',[]),
 '0160':('accept','家里已有类似风铃于是未买，在本上画颜色与植物园场景，最后回味是想象而非实际把物带走；一模一样后少流苏属口语近似加例外，建议更精确但不当强事实矛盾。',[]),
 '0007':('accept','同伴指出影子明暗和反光，我修改自己的画，他保一处未画准处待明日；不同纸面的动作不混同，未写全称完美。',[]),
 '0013':('minor_edit','孩子仅参观提问，刻刀一直由师傅操作；有专注手腕、袖口细节，但起首标题和围着蓝布衫需格式/搭配轻修。源卡成人区、软材料未明确完全兑现。',[('language_correct','慢慢雕字的师傅\n\n','机械标题前缀需删。'),('language_correct','围着一件洗得发白的蓝布衫','围一件衫搭配不自然，此处师傅穿衣可改穿着；不添加刀具操作。')]),
 '0082':('minor_edit','邀请忘垫同学坐、交换零食、共同收拾成立；坐在垫上同时抖四角缺起身动作，改起身持角便可自洽。',[('causal_coherence','我们并排坐着，双手抓住垫布的四个角','仍坐在垫上却用力抖四角使草屑全落，物理动作衔接缺少起身，需明确。')])}
# Only finite local operations, preserving all original events except stated source-card role repair.
ops={
 '0154':[('我们把它夹在书里','我们把它放进书包侧袋','与随后实际存放一致，不增添移动步骤。'),('“那我们把两张都留着吧，”我说','“那我把两张都留着吧，”弟弟说','按原卡将保留决定交弟弟，不是以原教师原答通过计数。'),('一张记录现在的样子，一张记录后来的样子','一张记录刚才的样子，一张记录现在的样子','两张均已完成，比较刚才与现在而非尚未发生的以后。'),('弟弟点点头，把两张画并排贴在墙上','我点点头，看着他把两张画并排贴在墙上','配合前句弟弟自作决定，哥哥改为陪伴回应。')],
 '0085':[('只剩最后两张了','电量只剩一点了','删除照片数与电量混用，保原低电量事实，不编造耗尽。'),('没有照片的辅助','没有翻看照片作辅助','已有前两张照片，明确只是回家作画未翻看，不否认照片存在。'),('虽然没能留下影像','虽然没能把沿途的景物都拍下来','修正已拍两张却无影像的矛盾，保后半路不用相机的经历。')],
 '0088':[('跟陌生同龄人合作\n\n','','仅删真标题前缀，保正文全部段落。')],
 '0121':[('一次不一样的小组午餐\n\n','','仅删真标题前缀。'),('外皮油亮，热气腾腾','热气腾腾','删除与未核实糯米鸡皮做法呼应的特征，不补新烹饪事实。'),('小林眼睛亮了，连忙打开他的饭盒，用筷子戳了戳糯米鸡：“那我教你个秘诀，蒸之前要在皮上扎几个小孔，不然容易爆开。”','小林眼睛亮了，连忙打开他的饭盒。','仅保原已有动作，删除未经核实的蒸制因果秘诀。'),('有的地方吃饭前要洗手三次，有的地方长辈不动筷晚辈不能先动。','','删无证据地域泛化，后文具体家规仍足以体现不同习惯；不捏造哪个家庭有什么规则。')],
 '0136':[('一张完成日期不同的拼贴\n\n','','仅删真标题前缀。'),('原本计划的一小时','原本计划的半小时','原文首句半小时是明确锚点，统一计划不改实际耗两小时与跨天。')],
 '0013':[('慢慢雕字的师傅\n\n','','仅删真标题前缀。'),('围着一件洗得发白的蓝布衫','穿着一件洗得发白的蓝布衫','修穿衣搭配，不改变人物动作或工作区。')],
 '0082':[('我们并排坐着，双手抓住垫布的四个角','我们站起身，分别抓住垫布的四个角','收拾抖垫先起身，保两个人合持四角和草屑结果。')]}
q={
 '0019':('写一篇活动室志愿者姐姐的写人作文。','写志愿姐姐帮助我们做手工的小事，写她陪新伙伴熟悉材料，又鼓励已有经验的我自己尝试。'),
 '0124':('写一篇给纸偶起名字的作文。','写一篇给纸偶取名的经历，讲讲同桌按表情提建议，我试想几个名字后作出选择。'),
 '0145':('写一篇夏天和家人晚归的作文。','写家人散步后在楼下多坐一会儿，和我看晚灯、听人声，再按约定一起上楼的情景。'),
 '0160':('写一篇没有买下纪念品的作文。','写出游时我喜欢一个风铃，想到家里已有类似的就没买，改在小本上画下颜色和地点。'),
 '0007':('写一篇善于观察的同伴的作文。','写和同伴画校园角落时，他指出阴影的明暗层次，也留下了一处没画准的地方。')}
reviews=[];edits=[];queries=[];checkedfiles={};fullinputhash=sha(INPUT.read_bytes())
for row in rows:
 job=row['job'];raw=row['raw'];m=job['metadata'];pid=job['id'];n=pid.rsplit('-',1)[1];old=row['raw_body']
 assert n in notes and old==raw['raw_text'] and sha(old.encode())==row['raw_body_sha256']
 assert raw['job_id']==pid and raw['job_sha256']==objsha(job)
 assert raw['input_sha256']==objsha({'system':job['system'],'prompt':job['prompt']})
 assert raw['finish_reason']=='eos' and raw['observed_stop_token_id'] in raw['effective_eos_token_ids']
 for f,hk in [('source_raw_file','source_raw_file_sha256'),('source_jobs_file','source_jobs_file_sha256')]:
  path=Path(row[f]);b=path.read_bytes();assert sha(b)==row[hk];checkedfiles[str(path)]=sha(b)
  source_rows=[json.loads(x) for x in b.decode('utf-8-sig').splitlines()]
  assert (objsha(raw) if f=='source_raw_file' else objsha(job)) in {objsha(x) for x in source_rows}
 decision,reason,issues=notes[n]
 rubric={k:True for k in ['topic_alignment','genre_appropriate','age_appropriate','facts_constraints','numbers_consistent','causal_coherence','perspective_consistent','language_correct','no_repetition','complete_ending','privacy_safe']}
 issueobjects=[]
 for k,quote,why in issues:
  assert quote in old,(pid,quote);rubric[k]=False;issueobjects.append({'key':k,'quote':quote,'reason':why})
 compliance={'source_card_all_explicit_details_followed':True,'deviations':[]}
 if n=='0154':compliance={'source_card_all_explicit_details_followed':False,'deviations':['保留两画由哥哥提议，而原卡指定弟弟决定。']}
 if n=='0085':compliance={'source_card_all_explicit_details_followed':False,'deviations':['已拍前两张而题名无拍照；相机只红电量未明确用尽；不是原题已遵从。']}
 if n=='0124':compliance={'source_card_all_explicit_details_followed':False,'deviations':['原卡要求编小段原创对话，实际只有我问一句并说明纸偶不会回答；可作命名经历，不作对话任务已完成。']}
 if n=='0013':compliance={'source_card_all_explicit_details_followed':False,'deviations':['木板未注明软材料；未明确成人工作区隔离边界；孩子仅观察不操作刀具的实际内容成立。']}
 rec={'sequence':row['sequence'],'document_id':pid,'parent_document_id':m['original_work_id'],'grade':m['grade'],'genre':m['genre'],'actual_genre':m['genre'],'artifact_scope':'完整叙事/描写习作','title':m['title'],
  'decision':decision,'reviewer':'Codex /root/legacy_review; independent full-text AI reading, not teacher self-review','reviewed_full_prose':True,'body_raw':old,'body_raw_sha256':row['raw_body_sha256'],
  'source_input_file':str(INPUT),'source_input_file_sha256':fullinputhash,'source_input_row_sha256':objsha(row),'source_job':job,'source_job_sha256':objsha(job),'source_raw_row_sha256':objsha(raw),'source_raw_file':row['source_raw_file'],'source_raw_file_sha256':row['source_raw_file_sha256'],'source_jobs_file':row['source_jobs_file'],'source_jobs_file_sha256':row['source_jobs_file_sha256'],
  'scope_policy_sha256':m['scope_policy_sha256'],'rubric':rubric,'issues':issueobjects,'full_body_reason':reason,'source_card_compliance':compliance,'observed_stop_token_id':raw['observed_stop_token_id'],'finish_reason':raw['finish_reason'],'source_hashes_verified':True,'original_raw_unchanged':True,'generation_status':'stopped24of176; these12 complete EOS rows, not claimed176 complete',
  'body_content_review_pass':decision=='accept','source_card_compliance_separate_from_content_pass':True,'query_review_pass':False,'training_ready':False,'deployment':False}
 reviews.append(rec)
 if decision=='minor_edit':
  new=old;change=[]
  for before,after,why in ops[n]:
   assert new.count(before)==1,(pid,before);start=new.index(before);new=new.replace(before,after,1);change.append({'field':'raw_body','before':before,'after':after,'reason':why,'start_in_previous_text':start,'end_in_previous_text':start+len(before)})
  title=m['title']
  if n=='0085':
   title='放下相机后的出游';change.append({'field':'title','before':m['title'],'after':title,'reason':'只改题名以匹配原实际先拍两张、后半程放相机的经历，保原卡题名与不遵从记录，不伪称原题无拍照完成。'})
  body=''.join(x.strip() for x in new.replace('\r','').split('\n') if x.strip())
  delta=[{'tag':tag,'before_start':a,'before_end':b,'after_start':c,'after_end':d,'before':old[a:b],'after':new[c:d]} for tag,a,b,c,d in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes() if tag!='equal']
  edits.append({'document_id':pid+'-local-editor-v1','parent_document_id':m['original_work_id'],'original_work_id':m['original_work_id'],'grade':m['grade'],'genre':m['genre'],'artifact_scope':rec['artifact_scope'],'title_before':m['title'],'title':title,'body_before_raw':old,'body_after_raw':new,'body_before_raw_sha256':sha(old.encode()),'body_after_raw_sha256':sha(new.encode()),'body':body,'body_sha256':sha(body.encode()),'raw_to_body_adapter':'strip and join nonempty lines; raw paragraphs separately retained; no content truncation','source_input_file_sha256':fullinputhash,'source_input_row_sha256':objsha(row),'source_raw_file':row['source_raw_file'],'source_raw_file_sha256':row['source_raw_file_sha256'],'source_raw_row_sha256':objsha(raw),'source_job':job,'source_job_sha256':objsha(job),'original_review':rec,'editing_operations':change,'complete_character_diff':delta,'full_unified_diff':''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile=pid+'/raw-before',tofile=pid+'/edited-after')),'edit_scope':'bounded_local_corrections; 0085 explicitly re-titled to actual produced events','creative_adaptation':False,'teacher_original_was_accepted':False,'body_review_pass':False,'query_review_pass':False,'independent_full_body_re_review_required':True,'new_parent_created':False,'training_ready':False,'deployment':False})
 else:
  assert n in q
  body=''.join(x.strip() for x in old.replace('\r','').split('\n') if x.strip())
  for variant,query in zip(['open_request','grounded_context'],q[n]):queries.append({'query_id':pid+'-'+variant+'-v1','parent_document_id':m['original_work_id'],'document_id':pid,'original_work_id':m['original_work_id'],'grade':m['grade'],'genre':m['genre'],'artifact_scope':rec['artifact_scope'],'title':m['title'],'variant':variant,'final_query':query,'final_query_sha256':sha(query.encode()),'body_raw':old,'body_raw_sha256':sha(old.encode()),'body':body,'body_sha256':sha(body.encode()),'raw_to_body_adapter':'strip and join nonempty lines; raw paragraphs retained; no truncation','source_input_row_sha256':objsha(row),'source_job_sha256':objsha(job),'original_body_content_independently_accepted':True,'source_card_compliance':compliance,'query_author_independent_approval':False,'query_review_pass':False,'final_query_review_required':True,'new_parent_created':False,'training_ready':False,'deployment':False})
def write(n,rs):
 p=OUT/n
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for r in rs:f.write(canonical(r)+'\n')
 return sha(p.read_bytes())
outputs={}
for n,rs in [('original-reviews.actual12.jsonl',reviews),('local-edits.actual7.candidate.jsonl',edits),('accepted-originals-query-variants.actual10.candidate.jsonl',queries)]:outputs[n]=write(n,rs)
manifest={'finished_at':datetime.now().astimezone().isoformat(timespec='seconds'),'input_file':str(INPUT),'input_sha256':fullinputhash,'reviewed_full_bodies':12,'sequence_range':[13,24],'original_decisions':dict(Counter(r['decision'] for r in reviews)),'source_card_detail_deviations':4,'edited_candidates':len(edits),'edited_independently_approved':0,'original_body_content_accepted':5,'accepted_original_query_variants':10,'queries_independently_approved':0,'new_parent_count':0,'source_files':checkedfiles,'outputs':outputs,'script_sha256':sha(Path(__file__).read_bytes()),'raw_modified':False,'GPU_calls':0,'worker_env_code_operations':0,'training_ready':False,'deployment':False}
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(manifest,ensure_ascii=False,indent=2))
