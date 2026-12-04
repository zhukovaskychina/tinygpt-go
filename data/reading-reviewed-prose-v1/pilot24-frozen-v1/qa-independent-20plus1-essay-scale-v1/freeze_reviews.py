"""Freeze actual non-author QA review; this script verifies bindings, not semantics."""
import collections,datetime,hashlib,json,pathlib
B=pathlib.Path(__file__).parent;ROOT=B.parents[3]
SOURCE=ROOT/'data/reading-reviewed-prose-v1/pilot24-frozen-v1/root-fulltext44-and-editorial-v1/edits.actual20.candidate.jsonl'
PRIOR=SOURCE.parent/'reviews.actual44.jsonl'
can=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
sha=lambda x:hashlib.sha256(x.encode('utf8') if isinstance(x,str) else x).hexdigest()
rows=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
assert sha(SOURCE.read_bytes())=='4f44011aa1e749c22cacc84b40ed31fa350613514e9e1fdde8fd4fa06ea87cca'
assert sha(PRIOR.read_bytes())=='d2d4313bd0bc1f2ada2cf902bab8f5acd547feb7dcbd726e884b125e8f0d0394'
edits=rows(SOURCE);prior=rows(PRIOR);byid={x['id']:x for x in prior};assert len(edits)==20
REASONS={
'001-q2':'根收据已明确听声后举手说话顺序支持，本次只核两个逐字证据及引号。Q/A/kind/reason均未改变，语义批准继承根收据，不称重新全文内容独审。',
'003-q2':'完整原文只有游戏动作与下次再起航，无月日；明明问话已写出，改问月日避开原来把已给言语答未知的错误。新答案不猜到访日期。',
'004-q2':'小明甩水之后紧接他赶紧拿起毛巾擦干；问答主语限定小明，不把一个人的后续动作推给所有排队同学，未添加擦手还是擦地的未明对象。',
'005-q2':'结尾分享饼干时心里比蜜甜是快乐、满足的比喻；不是又吃蜂蜜、不是饼干配料知识。问题、词义与本句情境对应。',
'008-q1':'完整原文我直接说妈妈喊我们吃饭，乐乐接先让侦探回家吃面并约下次冒险；本次暂停原因和下次继续相连。没有把找帽子改为暂停原因。',
'008-q2':'根收据已批准亮晶晶结合提出主意的兴奋解读；仅证据换为实际乐乐突然举手一句。Q/A/kind/reason均未改变，继承原语义批准。',
'009-q2':'全文介绍故事接龙玩法与两轮示例，没有具体月日，未知答案成立；这次为题面指代，不据此认证正文叙述了某日已发生的一场实玩，也不从举例的生日蛋糕推游戏日期。可选文风建议为短文有没有交代玩这个游戏的具体月日，但当前答案不与文内已给信息冲突。',
'012-q1':'根收据已批准带班级绿萝回家照料的概括；本次只核三个新证据的逐字文字与引号，Q/A/kind/reason不变，内容批准继承根收据。',
'012-q2':'全文给登记、次日下午抱回、养护卡文字及回家安置，没有最初种植日。不能把领回日期或卡片内容替代种下日期，未知明确且有界。',
'015-q1':'根收据已批准忘送生日卡、次日道歉补送的概括；本次仅核四个实际证据含阿明称呼与生日快乐原引号，Q/A/kind/reason不变，继承语义批准。',
'015-q2':'全文今天、昨天、第二天只给相对时间，无法推出阿明生日具体月日；生日卡已经明写，未再把礼物种类答未知。',
'016-q2':'完整幻想原文依次为进草地、向日葵钻出、小兔子触花瓣、花粉跳舞、两者坐花蕊听蜂歌。答案保留各自行动主语，未把向日葵和花粉动作归给两只动物，未将幻想当自然知识。',
'017-q1':'校园慢放键紧接脚步很轻与隐约篮球声，是原文声音动作转静的比喻。答案解释该处感受，不倒置琴房/美术教室路线，不推断松香物理来源。',
'017-q2':'完整上下文家长不说话、脚步轻及静谧所在句，支持安静宁静词义；未添加松香来自琴弦摩擦的未经支持解释。',
'018-q1':'根收据已批准擦桌聊天的亲子概括；本次仅核爸爸递抹布话语与家务像讲故事结句的逐字证据，Q/A/kind/reason未变，不另报全文内容复审。',
'021-q1':'根收据已批准拟人河精灵帮助阿明朗读停顿的概括；本次只核三段证据原文字符，Q/A/kind/reason未变，继承原语义批准。',
'022-q2':'完整原文先有正在扶正的总体过程，随后明确用脚压实浮土、又仔细立直；新问最后仔细立直之前，答案只取紧邻前一步，未宣称此前从没扶正。',
'023-q1':'全文回忆结句直接把午饭闲聊这些微小瞬间归为珍贵宝藏、纯粹温暖友谊，支持难忘原因；加煎蛋的说笑不能推断对午餐不满。目标阅读年级不作成年回忆叙述者年龄。',
'023-q2':'拧开汽水后气泡滋滋作响直接支持连续细小响声的语境释义；不额外引入气压或气体机制。',
'024-q2':'完整原文有外观、周末操作、妈妈说画得真认真与熟悉童年味道，但没有购买年份；磨旧或像老朋友不足以推出年份。妈妈评语已给，未知边界已改正。'}
all_sources={};out=[];counts=collections.Counter();marker_hits=[];name_hits=[]
markers=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']
names=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf8'))['forbidden_entities']
for line,x in enumerate(edits,1):
 c=x['full_source_candidate'];idx=c['source_index'];body=idx['source_body'];q=x['proposed_current_QA'];old=x['prior_QA'];pr=byid[x['id']]
 assert c['id']==x['id']==pr['source_candidate']['id'] and c==pr['source_candidate']
 assert x['parent_document_id']==c['parent_document_id']==idx['source_parent_document_id']==pr['source_parent_document_id']
 assert x['grade']==c['grade'] and sha(body)==x['source_body_sha256']==c['source_body_sha256']==idx['source_body_sha256']
 p=ROOT/x['source_file'];assert sha(p.read_bytes())==x['source_file_sha256'];original={v['id']:v for v in rows(p)}[x['id']];assert original==c
 actual={k:dict(before=old[k],after=q[k]) for k in old if old[k]!=q[k]};assert actual==x['exact_changed_fields']
 assert x['messages']==[dict(role='user',content='请阅读短文并回答问题。短文：'+body+'问题：'+q['question']),dict(role='assistant',content=q['answer'])]
 gr=c['full_teacher_generation_result'];job=gr['job'];raw=gr['raw']
 assert sha(can(job))==raw['job_sha256']==idx['job_sha256']
 assert sha(can({k:job[k] for k in ['system','prompt']}))==raw['input_sha256'] and raw['finish_reason']=='eos'
 for filekey,hashkey in [('source_raw_file','source_raw_file_sha256'),('source_jobs_file','source_jobs_file_sha256')]:
  p=ROOT/gr[filekey];assert sha(p.read_bytes())==gr[hashkey];all_sources[str(p.relative_to(ROOT)).replace('\\','/')]=sha(p.read_bytes())
 evidence=[]
 for quote in q['evidence']:
  starts=[];pos=0
  while (i:=body.find(quote,pos))>=0:starts.append(i);pos=i+1
  assert starts and len(starts)==1
  evidence.append(dict(quote=quote,start=starts[0],end=starts[0]+len(quote),occurrences=len(starts)))
 mode='evidence_only_literal_fix_with_root_semantic_approval_inherited' if set(actual)=={'evidence'} else 'changed_QA_semantics_full_source_support_review'
 if mode.startswith('evidence_only'):
  assert all(q[k]==old[k] for k in ['question','answer','kind','reason']) and pr['decision']=='revise'
  assert any(t in pr['reason'] for t in ['正确','准确','支持'])
 counts[mode]+=1
 for message in x['messages']:
  marker_hits += [m for m in markers if m in message['content']]
  name_hits += [n for n in names if n in message['content']]
 key=x['id'].replace('reviewed-prose-reading-','');assert key in REASONS
 out.append(dict(id=x['id'],parent_document_id=x['parent_document_id'],grade=x['grade'],grade_basis='source reading target inherited; not narrator age',decision='accept',reason=REASONS[key],reviewer='Codex /root/essay_scale AI non-author of these reading QA and root edits; not human/expert',independent_of_reading_QA_editor=True,review_mode=mode,full_source_read_for_changed_QA_semantics=not mode.startswith('evidence_only'),independent_QA_semantic_review_pass=None if mode.startswith('evidence_only') else True,QA_content_approval_inherited_from_root=mode.startswith('evidence_only'),root_original_receipt=dict(file=str(PRIOR.relative_to(ROOT)).replace('\\','/'),sha256=sha(PRIOR.read_bytes()),row_sha256=sha(can(pr)),original_decision=pr['decision'],reason=pr['reason']),current_question=q['question'],current_answer=q['answer'],current_QA_sha256=sha(can(q)),messages_sha256=sha(can(x['messages'])),source_body_sha256=sha(body),source_file=x['source_file'],source_file_sha256=x['source_file_sha256'],edited_candidate_file=str(SOURCE.relative_to(ROOT)).replace('\\','/'),edited_candidate_file_sha256=sha(SOURCE.read_bytes()),edited_candidate_line=line,edited_candidate_row_sha256=sha(can(x)),unchanged_source_parent_grade_body_verified=True,source_prose_quality_approval_inherited=True,source_prose_quality_reopened=False,actual_changed_fields=list(actual),evidence_literal_verified=True,evidence_offsets=evidence,teacher_input_sha256=raw['input_sha256'],teacher_job_sha256=raw['job_sha256'],teacher_eos_is_not_student_stop=True,QA_revision_fix_verified=True,split='inherited source-parent grouping; final split pending',new_writing_parent_count=0,student_codec_verified=False,student_stop_verified=False,training_ready=False,deployment=False))
assert len(out)==20 and counts['evidence_only_literal_fix_with_root_semantic_approval_inherited']==6 and not marker_hits and not name_hits
extra=byid['reviewed-prose-reading-006-q2'];c=extra['source_candidate'];idx=c['source_index'];body=idx['source_body'];q=c['teacher_proposed_QA'];assert sha(body)==c['source_body_sha256']==idx['source_body_sha256']
assert c['messages'][0]['content']=='请阅读短文并回答问题。短文：'+body+'问题：'+q['question']
extra_out=dict(id=c['id'],parent_document_id=c['parent_document_id'],grade=c['grade'],decision='hold',reason='题面具体是哪一位没有限定姓名等未知字段；原文已能按动作指出窗口前端着盛菜铁盆的阿姨。把整个身份指代答未知并非唯一自然读法；姓名未给，但这个边界只在teacher reason而未在学生问题中。',reviewer='Codex /root/essay_scale AI non-author reading QA reviewer; not human/expert',independent_of_reading_QA_editor=True,full_actual_source_read_for_QA_support=True,original_question=q['question'],original_answer=q['answer'],original_QA_sha256=sha(can(q)),original_candidate_row_sha256=sha(can(c)),source_body_sha256=sha(body),source_literal_evidence=[dict(quote='阿姨端着大铁盆',start=body.index('阿姨端着大铁盆'),end=body.index('阿姨端着大铁盆')+len('阿姨端着大铁盆'))],proposed_question_for_editor_review_only='食堂里端菜的阿姨叫什么名字？',proposal_is_not_approved_new_candidate=True,no_candidate_edited=True,original_root_receipt_unchanged=dict(file=str(PRIOR.relative_to(ROOT)).replace('\\','/'),sha256=sha(PRIOR.read_bytes()),row_sha256=sha(can(extra)),decision=extra['decision']),QA_content_review_pass=False,source_prose_quality_reopened=False,unchanged_source_parent_grade_body_verified=True,new_writing_parent_count=0,training_ready=False,deployment=False)
with (B/'reviews.actual20.jsonl').open('x',encoding='utf8') as f:f.write(''.join(can(x)+'\n' for x in out))
with (B/'review.extra006-q2.json').open('x',encoding='utf8') as f:f.write(json.dumps(extra_out,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
summary=dict(created_at=datetime.datetime.now().astimezone().isoformat(),actual_edited_candidates_reviewed=20,edited_decisions=dict(collections.Counter(x['decision'] for x in out)),review_modes=dict(counts),semantic_changed_QA_count=14,semantic_changed_unique_source_bodies_full_read=12,evidence_only_items=6,extra_original_candidates_reviewed=1,extra_decision='hold',extra_source_body_full_read=1,unchanged_prose_quality_not_reopened=True,scope_did_not_reaudit_other44_or_legacy1939=True,new_writing_parent_count=0,gpu_calls=0,student_training_performed=False,source_files={str(SOURCE.relative_to(ROOT)).replace('\\','/'):sha(SOURCE.read_bytes()),str(PRIOR.relative_to(ROOT)).replace('\\','/'):sha(PRIOR.read_bytes()),**all_sources},output_sha256={p.name:sha(p.read_bytes()) for p in [B/'reviews.actual20.jsonl',B/'review.extra006-q2.json']},script_sha256=sha(pathlib.Path(__file__).read_bytes()),six_marker_hits=marker_hits,held640_name_hits=name_hits,training_ready=False,deployment=False)
with (B/'summary.json').open('x',encoding='utf8') as f:f.write(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
print(json.dumps(summary,ensure_ascii=False,indent=2))
