import json,hashlib,collections
from pathlib import Path
B=Path("data/reading-reviewed-prose-v1/pilot24-frozen-v1");P=B/"qa-candidates-and-protocol-holds-v1/reading.actual44.candidate.jsonl";F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();H=lambda s:hashlib.sha256(s.encode()).hexdigest();assert F(P)=="bc998456881d4f5fe9410d4870d84854d33c1f07e84205fdfc8ec15bb41753a6";A=[json.loads(l) for l in P.read_text(encoding="utf-8").splitlines()]
# Q/A/evidence edits are explicit candidates, never edits to approved source prose.
E={
(1,2):dict(evidence=["忽然，那个熟悉的声音又响起了！","我立刻举起手，大声说：“是我！”"]),
(3,2):dict(question="明明是几月几日来玩划船游戏的？",answer="短文没有说明，无法确定。",evidence=[],reason="文中没有游戏发生的具体月日，不能由起航或下次等词推出日期。"),
(4,2):dict(question="小明甩过水后，接着做了什么？",answer="赶紧拿起毛巾擦得干干净净。",evidence=["水珠飞得到处都是。", "他赶紧拿起毛巾擦得干干净净。"],reason="明确只问小明，不把单个人的动作泛化为全体同学。"),
(5,2):dict(question="短文用“心里比吃了蜜还甜”形容什么心情？",answer="非常高兴、满足的心情。",evidence=["我们坐在沙发上分享着饼干，心里比吃了蜜还甜。"],reason="这里的甜是分享礼物时快乐感受的比喻，不是指真的又吃了蜂蜜。"),
(8,1):dict(question="为什么两个孩子决定下次再继续冒险？",answer="因为妈妈喊他们吃饭了，他们先暂停了布偶故事。",evidence=["可是妈妈喊我们吃饭了。", "下次再来继续冒险。"],reason="吃饭的呼唤是本次暂停并约下次继续的文内原因。"),
(8,2):dict(evidence=["乐乐突然举手，眼睛亮晶晶的。"]),
(9,2):dict(question="这次故事接龙是在几月几日玩的？",answer="短文没有说明，无法确定。",evidence=[],reason="文本介绍规则，没有给出实际游戏日期；原题庆祝胜利还预设了与无胜负相反的情节。"),
(12,1):dict(evidence=["爸爸，我想照顾那盆绿萝，可以吗？", "她指着一盆叶片油亮、挂着红色养护卡的小绿萝说：“这盆就归你啦！”", "回到家，我在阳台角落给它安了个家，旁边还放了一杯清水。"]),
(12,2):dict(question="这盆绿萝最初是哪一天种下的？",answer="短文没有说明，无法确定。",evidence=[],reason="卡片上的养护文字已经给出，不能装作未知；原文未给最初种植日期。"),
(15,1):dict(evidence=["我光顾着踢球，完全忘了这回事。", "阿明，", "昨天……昨天我太贪玩了，忘了给你过生日。", "虽然迟到了，但这句“生日快乐”终于送到了。"]),
(15,2):dict(question="阿明的生日是几月几日？",answer="短文没有说明，无法确定。",evidence=[],reason="文中有昨天和第二天的相对时间，却没有月日；已给生日卡不能当成不知道带什么礼物。"),
(16,2):dict(question="从它们走进草地到故事安静下来，依次出现了哪些情景？",answer="它们走进草地，向日葵钻出，小兔子摸花瓣，花粉跳舞，它们坐在花蕊里听蜜蜂哼歌。",evidence=["它们走进一片软绵绵的草地", "那只向日葵从土里钻出来", "它伸手摸了摸花瓣", "花粉飘起来，在空中跳起了圆圈舞", "它们坐在花蕊中间，听着蜜蜂哼着摇篮曲"],reason="顺序对应原文不同主体的情景，不能把向日葵和花粉的动作都说成两只动物完成。"),
(17,1):dict(question="为什么作者觉得原本喧闹的校园像被按下了慢放键？",answer="因为校园渐渐安静了，脚步声很轻，只能隐约听到远处的篮球声。",evidence=["原本喧闹的校园此刻像被按下了慢放键，脚步声变得很轻，只有远处隐约传来的篮球落地声"],reason="这些声音和动作变轻的描写，支持慢放键的比喻；原题把后到美术教室的动作倒作先前琴房气味的原因。"),
(17,2):dict(question="短文中的“静谧”是什么意思？",answer="安静、宁静。",evidence=["他们不说话，只是偶尔交换一个眼神", "脚步声变得很轻", "这片刻的静谧"],reason="上下文的人声和脚步声都轻，说明静谧指安静；不把松香错误定义成琴弦摩擦产生的气味。"),
(18,1):dict(evidence=["爸爸递给我一块干爽的抹布，指了指餐桌的另一头：“来，一人擦一边，顺便聊聊。”", "原来，做家务的时光，也能像讲故事一样有趣。"]),
(21,1):dict(evidence=["原来，这条小河是个爱听故事的精灵", "阿明觉得自己的朗读有了节奏", "他的朗读声更加自信，每一个停顿都恰到好处"]),
(22,2):dict(question="最后把木牌仔细立直之前，阿公先做了什么？",answer="用脚把周围的浮土压实。",evidence=["阿公喘着气，用脚把周围的浮土压实，又仔细地把牌子立直"],reason="明确问最后立直前的步骤，避免把前文正在扶正的过程混为还没开始。"),
(23,1):dict(question="为什么这些普通的午饭闲聊让“我”难以忘记？",answer="因为它们让“我”想起和阿远纯粹、温暖的友谊，是珍贵的共同回忆。",evidence=["那些看似微不足道的瞬间，在岁月的长河里沉淀成了最珍贵的宝藏。", "提醒着我曾经拥有过那样纯粹而温暖的友谊。"],reason="原文明确把普通瞬间与珍贵友谊相连；不从一句加煎蛋推断作者对午餐不满。"),
(23,2):dict(answer="形容发出连续、细小的响声，这里指打开汽水时气泡的声音。",evidence=["我接过汽水，拧开瓶盖，气泡滋滋作响"],reason="词义按上下文声音解释，无需额外声称具体压强或气体释放机制。"),
(24,2):dict(question="这台手动咖啡磨是哪一年买的？",answer="短文没有说明，无法确定。",evidence=[],reason="妈妈已经说了画得真认真，不能把具体评语当未知；原文未交代购买年份。")}
N={
1:("彩铃物品直接给出。","听声后举手说话顺序支持；仅证据引号需要原文字符。"),
3:("地垫假船完整概括可支持。","明明开头那句实际已给，原未知答案错。"),
4:("接水人小明明确。","原把他擦干泛化为同学们，改主语范围。"),
5:("香喷喷和装袋并不能充分推出未开袋闻香的原因，原理由把动作当解释，暂隔离这一因果题。","快乐比喻正确，问题引用多了我字且改写句子，改精确片段。"),
6:("食堂排队入座和渐热闹概括有据。","具体哪一位未明确姓名等身份；此问略宽但答不猜个人身份可成立，后续扩量应更具体。"),
7:("放喷壶直腰两动作直接支持。","我先问/爷爷答/互点头顺序支持。"),
8:("迷路并不能直接解释为什么找帽，改问有明确原因的暂停冒险。","亮晶晶描写兴奋可支持，原证据引号漏改不逐字。"),
9:("双人故事接龙规则概括正确，不是新作文或新规则独立学习证据。","不分胜负却预设胜利庆祝，不合已知前提。"),
10:("石叶物品均直接给出。","小鹿山路行动顺序有据，不因幻想石头说话设现实门。"),
11:("奶奶腿酸想歇是加休息格的明确原因。","暖暖是被理解/一起玩时温馨感受，可由上下文支持。"),
12:("班级绿萝带回照顾概括支持，仅引号证据非逐字。","养护卡文字实际明确给出，不能借未证全部内容就答一概未知。"),
13:("陶笛形状触感直接支持。","捧摩挲后试吹时序有据。"),
14:("有趣清脆绕口令吸引围观是上下文支持的普通推断，不强制每题必须出现因为。","舌头打结与前顺溜后卡住对比说明读不顺。"),
15:("忘卡/后悔/补送道歉概括正确，部分证据引号需逐字。","生日卡礼物已给，原未知答案错误。"),
16:("围裙特征明确，耳朵位置为童话。","列举包含花粉和向日葵动作，原问它们完成动作主体不清，改情景顺序。"),
17:("原解释把美术教室的动作倒推琴房松香汗味并外加机制，改问静景比喻。","松香不能定义为摩擦产生的气味，改以本文静谧释义。"),
18:("擦桌聊故事亲子内容准确，证据引号改原文。","左/右手确实未给，不猜具体手。"),
20:("不喜猜谜/直接踏实更快答应为明确原因。","活过来在画作语境为生动而非复活，释义可支持。"),
21:("河精灵教朗读停顿概括准确，仅证据原文修复。","衣色未给，可答无法确定。"),
22:("竹竿直接给出。","扶正过程前文已开始，改问最后立直前压土。"),
23:("原煎蛋推不满/珍惜多层原因过度，改用原文直接相连的友谊珍贵原因。","滋滋为连续细响，去额外物理因果并修原文证据。"),
24:("咖啡磨观察/声音香味/画下温馨记忆概括支持。","妈妈评价画得真认真已给，原未知答案错。")}
R=[];EDIT=[]
for x in A:
 seq=x["source_index"]["sequence"];qi=int(x["id"][-1]);key=(seq,qi);z=x["teacher_proposed_QA"];body=x["source_index"]["source_body"];d="hold" if key==(5,1) else "revise" if key in E else "accept";R.append(dict(id=x["id"],source_parent_document_id=x["parent_document_id"],source_candidate=x,full_actual_source_body_and_both_QA_read=True,decision=d,reason=N[seq][qi-1],reviewer="root AI non-author of teacher QA; not human/expert/blind evaluation",new_writing_parent_count=0,training_ready=False,deployment=False))
 if key not in E:continue
 a=dict(z,**E[key]);assert all(v in body for v in a["evidence"]),(key,a["evidence"]);ms=[dict(role="user",content="请阅读短文并回答问题。短文："+body+"问题："+a["question"]),dict(role="assistant",content=a["answer"])];assert ms!=x["messages"] or a["evidence"]!=z["evidence"]
 EDIT.append(dict(id=x["id"],capability="reading",category=a["kind"],parent_document_id=x["parent_document_id"],grade=x["grade"],messages=ms,proposed_current_QA=a,prior_QA=z,full_source_candidate=x,exact_changed_fields={k:dict(before=z[k],after=a[k]) for k in a if z[k]!=a[k]},source_file=str(P),source_file_sha256=F(P),source_body_sha256=H(body),editor="root AI author of this revision; non-author review pending",QA_content_review_pass=False,source_prose_unchanged=True,teacher_actual_new_target_generation=False,new_writing_parent_count=0,training_ready=False,deployment=False))
D=B/"root-fulltext44-and-editorial-v1";D.mkdir();files={}
for name,rows in [("reviews.actual44.jsonl",R),("edits.actual"+str(len(EDIT))+".candidate.jsonl",EDIT)]:
 p=D/name;p.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in rows),encoding="utf-8");files[name]=F(p)
m=dict(full_source_bodies_read=24,valid_QA_full_read=44,protocol_held_source_jobs=2,decisions=dict(collections.Counter(x["decision"] for x in R)),editorial_rows=len(EDIT),files=files,source_prose_reused_not_new_writing_parents=True,non_author_editorial_review_pending=True,training_ready=False,deployment=False);(D/"summary.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8");print(json.dumps(m,ensure_ascii=False))
