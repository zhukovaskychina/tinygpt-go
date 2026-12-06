import hashlib,importlib.util,json,pathlib,re
B=pathlib.Path(__file__).parent;ROOT=B.parents[2]
can=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
sha=lambda x:hashlib.sha256(x).hexdigest()
rows=lambda p:[json.loads(x) for x in p.read_text(encoding='utf8').splitlines()]
a=rows(B/'1401-1500-neighbors.final-v1.actual100.jsonl')
risk={1407:'同分享时照顾看清的读感目标，实际是围巾转半圈而非先找书页；教学目标相同不能证明作品独立。',1408:'同站位视角目标，实际为一座积木屋的高凳屋顶与地毯门口，没有照抄互换长凳位置的行动。',1409:'已替换未开盒留悬念的具体重复故事，新为画轮印、分清线索与来历推测。',1415:'同雪后树枝主题，本文走廊固定视点含花坛与进校脚印，不因季节场所细节自动认证独立。',1416:'与荷池景物共主题，实际正文若同样花叶水影空泛展开，应情节/全文相似合组；不凭题名唯一通过。',1418:'同车站清晨等候场景，留实际正文同构风险，正常同题材不做机械拒绝。',1419:'已替换课程表按明日一列收书的具体重复使用，改短筷形触感与一顿饭的学习。',1420:'与滚动球或圈共享滚动观察，实际物为带孔轮、侧倒、掌心看木纹，保留实际正文重复框架风险。',1425:'家庭留言同用途，已与妈妈同行、预计回来是计划，不能当作已回或独自出门；文书用途同类不算已证明独立。',1427:'同换餐桌位置目标，本文近公筷纸巾而顺手参与，不是按想聊天对象换位。',1434:'水面平静的表述已澄清，普通纸船物理与行动仍须教师成文后非作者审。',1451:'同门口伞收纳，湿伞滴水与倒净为本卡观察状态，旧篓为干伞；不凭容器换名认定独立。',1453:'同学欢迎目标但实际房门学口语而非门垫变花；共有幻想学习框架风险留成文合组。',1455:'借出方向小禾物主已交小舟、后天需还；文书读者年级不等于署名身份。',1459:'与运动会旁观递水共有框架，本卡承诺赛前不喊、赛后沟通是焦点；不能仅换加油媒介证明独立。',1465:'已替换拒当介绍者仍帮接任稿的旧情节，新为肖像不公开但贡献另一插画的边界。',1466:'同合照选择主题，本文已听理由并同意公用另一张、自己的另存，实际成文仍需和未发言旧文合组。',1468:'同两种画法并存教学目标，具体夜空涂色与留白而非春景出行或云命名，目标重复不是新作认证。',1470:'双记录视角目标重复，具体递纸/桌尾空杯，但未给活动持续或结束时间，不添原文未知事实。',1473:'与下棋输后复盘有同框架风险，不凭叔叔换我或不同视角证明独立。',1475:'同体贴提醒休息，本文我选择再画一点而同伴等，不是两人去休息，实际正文保持选择状态。',1477:'与二遍听故事共有耐心主题，本卡角色关系图与讲回验证是实际行动，不凭角色互换证明新作。',1482:'同大雨前景，本文看台固定站位球场收器材至初雨，与家中看路人不同，留实际描写结构重复风险。',1483:'已替换葡萄架相同仰平低视点景，新为修剪后树冠露天与清地碎叶。',1487:'同放大观察功能，实际为柔软放大页看书字非圆镜看叶，不能单凭材料差异计独立。',1488:'已替换沙包形触感加抛捡同事件，改布号穿戴及辨组，非新增游戏规则。',1489:'同针线收纳用途且同铁盒材质题材交叉，保留实际状物框架风险，不称语义独立通过。',1492:'已替换纸胶带卷看撕贴的实际重复，改瓷筷架与摆餐具。',1493:'同蒲公英童话旅途题材，本文先听完母亲故事再自主出发，实际成文不应照抄旧蚂蚁带路。',1495:'与包铃静音探访共同关心主题，本文幻想丝带表情至朋友醒，再响一声，非仅替换同名角色。',1497:'同毛线线尾回家记号存在框架风险，实际目的为看围巾不是滚球游戏；留实际成文合组。',1498:'已替换换物归还并取净纸签，改画册已还但封角新增折痕，愿商量未声称对方已同意修整。',1500:'已替换因家人外出不能赴约的旧情节，改两图公开使用范围不同，物尚未交出。'}
n=[]
for x in a:
 t=x['nearest_cards'][:2]
 n.append(dict(sequence=x['sequence'],author='Codex /root/essay_scale AI card and natural question author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[z['id'] for z in t],read_top2_full_briefs=[z['content_brief'] for z in t],reason='实际阅读全文本卡与初top2；有限修改后仅复读真实变化的新近邻。'+risk.get(x['sequence'],'普通题材共享不按相似分机械拒绝；卡与字面唯一不是实际情节独立和成文质量认证，留后续实际正文合组。'),independent_review=False,qualified_independent_work=False))
with (B/'1401-1500.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8') as f:f.write(''.join(can(x)+'\n' for x in n))
spec=importlib.util.spec_from_file_location('auditor',B/'audit_first100.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
old=[];files={}
for p in m.OLD_PATHS:
 z=rows(p);old+=z;files[str(p.relative_to(ROOT)).replace('\\','/')]=dict(rows=len(z),sha256=sha(p.read_bytes()))
ids=[x.get('id',x.get('source_card_id')) for x in old];briefs=[x.get('content_brief',x.get('brief')) for x in old]
assert len(old)==len(set(ids))==2100
proof=dict(actual_old_rows=len(old),unique_ids=len(set(ids)),unique_title_and_brief=len(set((x['title'],b) for x,b in zip(old,briefs))),unique_briefs=len(set(briefs)),source_files=files,semantic_independence_established=False)
with (B/'old-card-source-dedup.first100.actual.json').open('x',encoding='utf8') as f:json.dump(proof,f,ensure_ascii=False,sort_keys=True,indent=2)
p=(B.parent/'body-batch-v14/freeze_second100.py').read_text(encoding='utf8')
p=p.replace('1301-1400','1401-1500').replace('body-v14-','body-v15-').replace('plan_version=14','plan_version=15').replace('),1301):','),1401):').replace('sequence_range=[1301,1400]','sequence_range=[1401,1500]').replace('old_card_count_indexed=2000','old_card_count_indexed=2100').replace('actual16.jsonl','actual10.jsonl').replace('old-card-source-dedup.second100','old-card-source-dedup.first100').replace('audit_second100.py','audit_first100.py').replace('1401-1500.revised-v2','1401-1500.revised-v1').replace('1401-1500-neighbors.final-v2','1401-1500-neighbors.final-v1').replace('1401-1500-neighbors.initial-v2','1401-1500-neighbors.initial')
p=p.replace("BASE/'1401-1500.followup-revisions.actual1.jsonl',",'')
focus={1407:'推荐转身让朋友看清围巾小花的动作，谈分享中的照顾',1408:'比较高凳与地毯位置各自所见，理解两张画的不同',1409:'分清轮印线索与来历猜测，保留故事没有给出的答案',1434:'比较两次扶船与放手的行动，谈合作方式',1435:'理解回家慢哼、第二天送画的回应，也可谈自己会怎样表达喜欢',1436:'谈结束时的余味，分清已讲完与尚未编出的故事',1467:'根据追赶与并肩同行想象节奏，谈自己的感受',1468:'理解深蓝涂满与留白两种画法，也可谈自己的偏好',1469:'为故事拟一个小题，用换角与留意同伴出入的行动解释',1470:'比较两端所记的细节，保留活动持续和结束时间未知'}
p=re.sub(r'QUESTION_FOCUS=\{.*?\}\n',lambda _: 'QUESTION_FOCUS='+repr(focus)+'\n',p,count=1)
p=re.sub(r'preparation_basis=".*?",reading_approach_counts=', 'preparation_basis="Within the already approved6000 source works and3000 high-grade complete compositions; future card allocation remains50/60/90 per200. These cards do not certify qualifying prose, global independence or readiness; curriculum essay20percent is unchanged.",reading_approach_counts=',p,count=1)
with (B/'freeze_first100.py').open('x',encoding='utf8') as f:f.write(p)
v=(B.parent/'body-batch-v14/verify-frozen-second100.py').read_text(encoding='utf8').replace('freeze_second100.py','freeze_first100.py').replace('1301-1400','1401-1500')
with (B/'verify-frozen-first100.py').open('x',encoding='utf8') as f:f.write(v)
print(json.dumps(proof,ensure_ascii=False))
