import json,pathlib,hashlib,difflib,collections
B=pathlib.Path('data/balanced-writing-v1/body-batch-v10');P=B/'501-550-comprehensive-joint-independent-v1/local-editor18-v1/bodies.actual18.candidate.jsonl';H=lambda s:hashlib.sha256(s.encode()).hexdigest();F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert F(P)=='a8b3d125a6bb86b4c5692820051f8978ddad894997caca53bffbe9d402579371'
A=[json.loads(l) for l in P.read_text(encoding='utf-8').splitlines()]
notes={502:'通知日期/受众/交书方式准确，未给星期已删。',504:'日期/时段/落款与尚待批准明确，未给班级年份已删；清扫归位完整。',505:'尊重自愿且已有水杯/自带饮水/包装收纳符合题，不擅认年级身份。',508:'鞋留待修架与次日取鞋衔接，具体问答清楚；不冒称原稿递爸爸必不可能。',512:'空篮与原卡状态一致，稻草/轮印/回家景物完整。',517:'模仿弟弟与题目一致，趴到站可有普通省略，不要求每个姿态转换逐帧。',519:'回到爸爸前挥手/停稳下马/讲花车完整，引号已修。',520:'喊与传回相似声音、再听清楚衔接，引号已修；不当声学定量验证。',521:'实际灰印比较改为擦浅，不把未给纸薄作残印原因。买好/递纸可省略普通交易动作。',528:'储藏篮与开头安静照应，有存果子的因果明确；一致场景扩展不作为封闭阅读提取验收。',530:'亭外到窗口人与报纸层次清楚。刚到晚报未证必错，编辑收窄不声称排除所有早晨卖晚报情形。',531:'名字想不起但记得神态可并存，回忆/指点动作完整，烟斗别耳未凭未知尺寸判不可能。',532:'等候区泡沫/水沟/擦车完整，引号已修，不按未知洗车工序造硬性错误。',536:'秤砣沿杆移动/平衡看刻度语义准确，替换原千斤比喻为解释是明确编辑版，不声称所有比喻均事实错。',538:'同门木/铁统一；外公从沟边去关门可有普通移动省略，水流低处相对地形未给不判逆流。',544:'先听孩子具体喜欢处再转述，有真实先后；布面与源卡一致，非替孩子假说或假引同行赞扬。',547:'带走自带包装明确；景区禁止继续上行不等于禁止在现凉亭休息，无新合规门。',549:'确认来访目标点头与后文同目标一致；图上路线可示意，未按未知全校地形判多次左转冲突。'}
assert set(notes)=={x['sequence'] for x in A}
R=[]
for line,x in enumerate(A,1):
 t=x['body_before_raw'];assert H(t)==x['source_body_raw_sha256'];assert x['full_original_input']['body_raw']==t
 for op in x['editing_operations']:
  assert H(t)==op['before_sha256'];s,e=op['start_in_previous_text'],op['end_in_previous_text'];assert t[s:e]==op['before'];t=t[:s]+op['after']+t[e:];assert H(t)==op['after_sha256']
 assert t==x['body_after_raw'] and H(t)==x['body_after_raw_sha256']
 assert x['question']==x['full_original_input']['question'] and H(x['question'])==x['question_sha256']
 assert ''.join(t.splitlines())==x['derived_single_paragraph_body'];assert H(x['derived_single_paragraph_body'])==x['derived_single_paragraph_sha256'];assert x['proposed_messages']==[dict(role='user',content=x['question']),dict(role='assistant',content=x['derived_single_paragraph_body'])]
 assert not any(tag in m['content'] for tag in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】') for m in x['proposed_messages'])
 R.append(dict(sequence=x['sequence'],parent_document_id=x['parent_document_id'],source_file=str(P),source_sha256=F(P),source_line=line,body_raw_sha256=x['body_after_raw_sha256'],derived_single_paragraph_sha256=x['derived_single_paragraph_sha256'],question_sha256=x['question_sha256'],decision='accept',body_decision='accept',query_decision='accept',reason=notes[x['sequence']],actual_full_new_body_card_question_and_edit_read=True,full_original_reconstructed_by_all_checked_operations=True,reviewer='root AI independent of comprehensive_trainer local editor; not human/blind',student_codec_verified=False,training_ready=False,deployment=False,new_parent_count=0))
D=B/'501-550-edits18-root-independent-v1';D.mkdir();p=D/'reviews.actual18.joint.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in R),encoding='utf-8');(D/'summary.json').write_text(json.dumps(dict(full_read_pairs=18,accept=18,source_sha256=F(P),receipt_sha256=F(p),training_ready=False),indent=2),encoding='utf-8');print(F(p))
