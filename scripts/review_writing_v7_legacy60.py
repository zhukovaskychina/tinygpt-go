"""Authored independent full-text receipts for assigned writing-v7 IDs 0041–0100.

This script binds already-read semantic decisions to frozen actual prose. It
does not generate, repair, or automatically infer correctness of any body.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path

from curate_balanced_writing import DRAFT_RUBRIC,body_receipt_flags,load_scope_policy

SOURCE=Path('out/balanced-course-training-20261203/writing-v7-200-review-inputs-v1/legacy-41to100.jsonl')
SOURCE_SHA='105b0d4876b908ad3675e8de6b1a5643aa5973432626d8e9ac12b5e69ad7c990'
OUTPUT=SOURCE.with_name('legacy-41to100.reviews.jsonl')
POLICY=Path('data/balanced-writing-v1/scope-v2/contract.json')

ACCEPT={
44:'户外记录夕阳追不上变化，取舍色块后保留未完成状态，有观察、行动和感受的完整收束；比喻捉迷藏不是天体事实断言。',
45:'从不喜欢无台词到观察树枝、练姿势、认真演出的变化完整；舞台风与树的比喻可作表演情境，不要求真实树上台。',
46:'纸墙折歪、暂停、看图展开重折到留下折痕但能站稳，成品身份未被替换；不是把一切瑕疵抹成全新。',
47:'对同一首慢歌的兴趣通过句尾轻重与合唱练习渐变，音乐感受属主观体验，没有科学全称保证。',
49:'旧日记中的冲动事件到现在不同理解、补记而不涂旧字，前后态度转变明确；文中家人/同学均是虚构作文人物。',
51:'做书签的选纸、画图、写自我提醒、夹书有完整过程。没有给真实原著名，不因狐狸与葡萄意象就擅认成某篇寓言的标准寓意；仅作虚构制作记事。',
53:'先慢读和纠音再加速、正式表演宁慢求清楚，改进与结果相连；没有奖项但有满足，不凭空补获奖。',
55:'提供拆句前后真实文本并展示读声差异，内容保持而断句变化，写作发现有可见依据。',
57:'未获奖的失落到看到自己进步、再练一幅花，旧画与新画均在叙事中说明；后来挂新画不等于声称原画获大奖。',
60:'一次虚构课堂读诗的节奏对比和录音回听，未给真实作品名称/作者/章节；同样读法可再次录制，不凭叙述概述顺序就断言能恢复未录声音。',
61:'先清门外杂物、家人配合扫楼梯、收工具不挡路，劳动目标实际完成，没有突然换成别人的成果。',
62:'淘米时水流太急到学习慢倒、搅洗并交给妈妈煮，成人参与明确，未写孩子独自操作电锅。',
65:'成人检修而孩子擦车架、避开链条，贴纸引出学车回忆，最后归位，现实动作与回忆层次可分。',
66:'先从袋中留下集体画纸，再按当场标识分类收尾；颜色只是该场景桶标，不当全国通用分类标准认证。',
67:'老师指导分次平稳搬盘，交指定回收处并道谢，任务有收束；一地餐盘可为杂乱食堂的虚构环境，不据非理想环境本身判不可能。',
70:'孩子负责剥洗葱、妈妈负责切，家人同场做饭，喷嚏与香气属普通感受，未变成独自切菜操作课。',
73:'从叠乱到铺平中线、入柜、次日见折痕，一个小事件完整。衬衫/衣柜拉链未明确对象，不把少见带拉链衣物一律判物理不可能。虽212字仍完整短习作，不改来源四年级凑配额。',
75:'成人示范松土、戴手套试拔、带土根和清洗品尝衔接；尽量少沾泥不是保证地下萝卜无泥，也未称每根都轻松。',
78:'提前收鞋留通道、开灯、猫眼确认父母后开门，等待到迎接有完整结果；家里的大人指家庭成员，不代表他们此前已在屋里。',
79:'替仍赶作品的同学扫纸屑，再保存大纸角、收剪刀，两种收尾目标都完成；不以没有照抄卡片动作先后拒绝。',
80:'盘太满不稳到分两盘再分享，颜色与家庭选择具体。切块带皮苹果可显红，葡萄也可切片，不机械将颜色/量词当科学矛盾。',
81:'检查底角后展开重折，轻积木试放再回家装橡皮，修正与使用连贯；未扩大成任意承重。',
84:'清晨收摊虽少见，不等于绝不可能，本文未给营业制度；清理剩菜、扫细垃圾、跟亲戚离开有完整劳动过程，不只因未按卡片叠空筐拒绝。',
86:'公共用品取出、检查、按区域归位并保常用层，彩笔回忆有明确回到当次整理，目的完成。',
87:'父亲缝、孩子递线、修后划痕仍在，没有将局部修补冒称全新；焕然一新在文中局部伞面是修辞，不否定伞柄旧痕。',
88:'布球放熟悉角落、等猫闻新垫后趴下、不强抱，观察与照料完整；似乎满意是明示主观判断，不是断言知道动物心理。',
89:'边看电视漏油迹到关电视专心擦完再看，因果与目标清楚；末句经验感悟不作数学意义的万能算法。',
90:'起初认真分材料不保证绝不会漏，发现少线后从备用补上并回收多余，修正环节完整，未将检查一词当无误保证。',
91:'传同伴没进后共同回防，下一次自己进球是新增一回合，不是把同伴先前未进偷偷改为进；没有因新增成功就机械判卡片违约。',
92:'近距轻传、摆手尝试、信心渐起到再传回，情节完整；回忆中对当阶段自信的夸张不等同任何速度任何球都保证接住的训练定律。',
93:'意识到自己站位问题、道歉再盯区域，事件重心是责任与合作；班级自订比赛可以约定平局，不套职业联赛规则机械否定。',
94:'开放步道成人同行、从乱冲到放慢、预定点休息再回起点，顺序与角色清楚，未出现涉险登顶。',
98:'家人同行、湿处小心慢行再停下伸展，没有明确写冒险冲水洼；湿润与必然危险湿滑不等同，不能仅凭雨后题材判错。',
99:'教练在练习区指导，戴护具也不逻辑保证永不擦伤；有小擦伤的虚构生活事件适龄，但不作为受伤处置指南。转弯到平稳停下的目标实际达成。',
100:'观众站指定区举牌、不跨跑道，赛后递水与运动员表达感受，人物行动和参与方式一致。',
}

# decision, evidence tuples(rubric, exact quote, reason), scope rationale.
NONACCEPT={
41:('minor_edit',[('facts_constraints','读完《一个故事》','未明确这是原创片段，反复以那本书/书中精髓作书评依据。不是已证明假托某本真实名著，但新书感合同要求明确原创且不借真实书名，需先补明来源框架再复审。')],'阅读交流的删梗概补感受过程完整；只提出明确原创片段的边界修订，不擅自改成真实原著或声明改后通过。'),
42:('minor_edit',[('perspective_consistent','同时尽量保持头部在水中','此时仍是站池边练动作，后面才写扶腰下水，需交代池边俯身浸脸还是岸上动作，避免读者误认尚未下水却已全身练水中动作。池边可以局部浸脸，不断言绝对物理不可能。')],'成人看护浅水练习主线完整，局部空间/动作阶段需清楚；不因水题材自动追加医学警告或判全篇失格。'),
43:('minor_edit',[('language_correct','绊倒了绳子','绳子不是被人绊倒的主体，应为被绳子绊住/跳到一半绊绳。')],'跟节奏、轮流数与进步连贯，修一处动宾搭配。'),
48:('minor_edit',[('language_correct','棋盘旁的小观众今天下午','标题被机械拼到正文首句，移除重复标题或分清标题与正文即可，不把其余内容判错。')],'守观棋规则、记走法、结束再交流完成，只有前缀格式小修。'),
50:('reject',[('facts_constraints','左右两侧的风箱','常规手风琴两侧是旋律键盘与低音按钮，风箱连接两侧琴体。正文把部件位置写成两侧风箱，不能作为真实陌生乐器发现的正确结构范文。')],'需要重新核清乐器结构和按键/风箱的动作描述；不替作者编一个罕见型号来兜底，也不直接改后自证通过。'),
52:('minor_edit',[('language_correct','球场边学记分今天下午','标题连在正文首句，属于明确格式小修。')],'先记再报、结束核对的过程成立，保原年级体裁。'),
54:('reject',[('facts_constraints','和你奶奶家的那个很像','公共解说牌被写成知道叙述者奶奶家私人物件，突破普通民俗展的知识边界；应由叙述者或家人比较，而非牌上如此写。'),('perspective_consistent','解说牌上这样写着','将家庭专属比较误归给公共展牌，发言者/信息来源错位，不是普通比喻。')],'历史展品年代在虚构展中可设定，但公共牌不能无说明知晓特定观众家庭，原稿隔离。'),
56:('reject',[('facts_constraints','这只鸟叫红尾雀，是一种常见的小型鸟类','鸟名的标准/俗名含义及常见性未核实，泛称颜色鲜艳不足以支持确定识种；只可先待查，不自行改成另一个鸟种。本条是不确定知识隔离，不声称世界上绝无此俗名。')],'观鸟记录过程适龄，但确定性科普标签尚缺依据，需真实可核种名/特征或新稿明确待查；白头鹎处带可能且待查，不作为确定识别错误。'),
58:('minor_edit',[('language_correct','发现蝴蝶结确实很紧，不会松开','需把系牢和勒得过紧区分，建议明确系稳且松紧合适，不把越紧越好当学习目标；叙事省略绑结细节不据此断言蝴蝶结绝不可能打成。')],'母亲指导与独立练习可用，局部松紧表述需修，未实际编辑。'),
59:('minor_edit',[('facts_constraints','我们选了一首小诗，叫做《秋日私语》','来源未给可核原诗，却作为课文配声的具名作品叙述；新边界应明确原创秋景片段，不能让合成情节被当某真实作品依据。同名标题不自动证明是某首名曲/真实诗的内容。')],'声音与朗读配合的事件完整，修订应去未核具名归属、明确原创，再独立复审。'),
63:('minor_edit',[('language_correct','以免弄脏报纸','报纸刚设为接散土的垫层，轻放的目的应是少散土/护地面，而不是保护接土报纸不脏，修清指代目的即可。')],'分工和小盆移动有收尾；不假称这一字词修完就专家确认全部养护细节。'),
64:('minor_edit',[('causal_coherence','太阳渐渐升高','题目与开篇是午后，却突然用太阳继续升高推进，普通场景时序不清，可换中性阳光描写或午后日渐西斜，不擅添罕见地方时背景。')],'晒被与收叠过程完整，修局部时间景物表达，不把阳光味道的比喻当科学错误。'),
68:('minor_edit',[('language_correct','我抬头望向天空，发现自己的手上有泥土','视线动作与所见对象连接不自然，未写举手挡光等动作，宜改为低头看手等清楚观察，不称绝无同时注意到手的可能。')],'成人示范、摘取、回家择筋为主线，成熟豆荚语境可限制后来所有的范围，不机械将所有判成把未熟全摘。'),
69:('minor_edit',[('language_correct','尽量不让刷子碰到鞋面造成损伤','刷鞋必需接触鞋面，此处意图应为不让用力刷导致损伤；把动作与损伤条件说清，不当成刷子可悬空除泥的科学主张。')],'取鞋带、慢刷、分开通风晾干成立，局部复句需要消除歧义。'),
71:('minor_edit',[('facts_constraints','轻轻晃动花盆，让多余的水分流走','湿润不自动等于有可排的积水，不能把轻晃作为所有湿盆的通用处理。需交代真有积水及按老师说明处理，或删掉这个未经支持的养护做法，不替作者编植物需求。')],'照料/擦水/记录主线成立，但个别养护方法需澄清；不把所有轻晃都断言必然伤植物。'),
72:('reject',[('facts_constraints','用胶带将缺页的部分粘好，确保书本完整无损','源状态为缺页，没交代找到原页或补齐内容，只有粘胶带不足以推出内容完整无损；不能用结果句代替缺失步骤。')],'可报告缺页待处理，不直接把缺失内容当已恢复，原稿隔离；若其实是脱页在手，须在新稿明确再审。'),
74:('minor_edit',[('language_correct','把它们一本本放进文件夹','前指旧试卷，未说明装订成册，一份份/一张张更恰当；只作量词精度修订，不断言试卷绝不能成册。')],'清桌、保资料与纪念物、清出空间闭合完整，只有字词小修。'),
76:('minor_edit',[('language_correct','满载而归的报纸捆','满载而归的主语应是载物的人/车，报纸捆本身不是回收载具；可换一捆捆整理好的报纸，不据不贴切成语否定全篇。')],'理齐、捆扎、记录15捆与配合劳动过程完整。'),
77:('reject',[('facts_constraints','不攀窗也不站高处','正文先明示此边界，随即搬凳站上去擦窗框和玻璃，场景没有交代怎样满足自己的作业边界，不能只靠首句安全声明放行。'),('perspective_consistent','站在上面，用干净的抹布轻轻擦拭窗框和玻璃','任务从室内窗台变为站凳擦窗框玻璃，动作场景需重新核清；不据此声称所有小凳都属于危险高处。')],'原稿的承诺/动作框架不一致，需另稿落实可核边界再复审，不把未交代的稳定低凳/成人看护补成事实。'),
82:('minor_edit',[('language_correct','院子里的落叶秋风起了','标题机械接到正文，分开或移除即可，不当其余全部内容错。')],'避风尝试、改变扫法并保留树下覆盖有收尾；从上往下可为虚构庭院具体方向，不推广成对任何风都有效的算法。'),
83:('reject',[('causal_coherence','在书包里翻找作业本和课本','开头实际困难是包内找学习用品，后文用柜子收书包却总结为解决房间找包，核心问题被换掉。'),('topic_alignment','不再需要在房间里到处寻找','新旧包反复切换，门边旧包并没交代移走却称不用再担心碰到；结果未落实开头那项具体困难。')],'不是因为没照抄卡片而拒绝，是当前正文的起因与所声称解决的问题不一致。'),
85:('minor_edit',[('causal_coherence','有些衣服已经快干了，便把它们取下来，叠好放在一边','快干不等于已干，作为晾干后收叠的劳动范例需写清等干再叠或已经干了，不把阶段悄悄当完成。')],'后段袜子已干并检查后收起成立；仅先收其他衣服的阶段需清楚，不由剩湿衣服这个俗称一律判全篇矛盾。'),
95:('minor_edit',[('language_correct','操场上的羽毛今天下午','标题机械接入首句，单列或去重。')],'避风练习再比赛有结果；人物的团结感悟是鼓励性话语，不当科学全称保证，但不称它证明所有困难必能克服。'),
96:('reject',[('causal_coherence','我们队伍的力气用得比较集中','同一个说话者/队伍后面又认可力气分散，没有分时/分方向等交代，力量描述反转。'),('perspective_consistent','对方随后答对','证据定位见正文问“那你们队伍的力气用得比较分散？”紧接回答“对”；此处保存实际逐字证据时由程序校正为确切句子。')],'主要是对话主体与集中/分散状态冲突。15比15虽不常见但可有班级自定计分，不单据分值或平局套职业规则判错。'),
97:('reject',[('causal_coherence','心里默默比较了两次动作','刚写一次起跳落地就比较第一次/第二次，后面又开始第二次尝试，叙事时序把尚未写发生的第二次提前当已完成。'),('numbers_consistent','第二次尝试时','与前面已完成第二次比较的状态重复，需重新安排事件顺序，不能用末句鼓掌替代。')],'不是要求必须破纪录或所有动作步骤详尽，是当前两次尝试的实际顺序不一致。'),
}


def file_sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build():
    assert file_sha(SOURCE)==SOURCE_SHA and not OUTPUT.exists()
    policy,policy_sha=load_scope_policy(POLICY)
    docs=[json.loads(x) for x in SOURCE.read_text(encoding='utf-8').splitlines()]
    assert len(docs)==60 and set(ACCEPT)|set(NONACCEPT)==set(range(41,101)) and not set(ACCEPT)&set(NONACCEPT)
    receipts=[]
    for doc in docs:
        i=int(doc['document_id'].split('-')[-1]);assert 41<=i<=100
        assert hashlib.sha256(doc['body'].encode()).hexdigest()==doc['body_sha256']
        assert doc['source_metadata']['scope_policy_sha256']==policy_sha
        rubric={k:True for k in DRAFT_RUBRIC};issues=[]
        if i in ACCEPT:decision='accept';reason=ACCEPT[i]
        else:
            decision,problems,reason=NONACCEPT[i]
            for key,quote,why in problems:
                # This particular placeholder is a reviewer drafting locator, not
                # source evidence; bind it to the actual dialogue quote before use.
                if i==96 and quote=='对方随后答对':quote='“对，”小明回答'
                assert quote in doc['body'] or quote in doc['title'],(i,quote)
                rubric[key]=False;issues.append({'key':key,'quote':quote,'reason':why})
        row={'document_id':doc['document_id'],'title':doc['title'],'body':doc['body'],'body_raw':doc['body_raw'],
          'paragraphs_raw':doc['paragraphs_raw'],'body_sha256':doc['body_sha256'],'policy_sha256':policy_sha,
          'scope_policy_sha256':policy_sha,'decision':decision,'grade':doc['grade'],'requested_genre':doc['genre'],
          'actual_genre':'记叙','artifact_scope':'完整叙事/描写习作','rubric':rubric,'issues':issues,'scope_reason':reason,
          'reviewer':'Codex legacy_review AI independent full-prose audit, not Qwen self-review or human/expert certification',
          'reviewed_full_prose':True,'source_partition_sha256':SOURCE_SHA,
          'source_row_sha256':hashlib.sha256(json.dumps(doc,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
          'fiction_scope':'synthetic school composition; first person is fictional narrator, not asserted user biography',
          'grade_and_requested_genre_preserved':True,'source_unchanged':True,'body_was_not_edited':True,
          'proposed_edits_are_not_reviewed_new_bodies':True,'training_ready':False,'deployment':False}
        if i in (41,51,59,60):row['book_attribution_scope']='No supplied real original text was verified. Do not attach synthesized incidents/feelings to a real author, book, chapter, or actual textbook; see decision for required original-fragment clarification.'
        if i==50:row['fact_references']=[{'url':'https://hohner.de/en/education/discover-the-hohner-xs','title':'HOHNER XS parts: keys, bass buttons, bellows, reed block','scope':'primary manufacturer structural explanation, not certification of this fictional lesson'}]
        if i==56:row['uncertainty_note']='Do not infer nonexistence from a search miss. Some broad government inventories use the vernacular string 红尾雀; no taxonomic mapping/diagnostic source established for this described individual.'
        assert not body_receipt_flags(row,doc,policy['artifact_scopes']),doc['document_id']
        receipts.append(row)
    with OUTPUT.open('x',encoding='utf-8',newline='\n') as f:
        for row in receipts:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
    manifest={'source_sha256':SOURCE_SHA,'policy_sha256':policy_sha,'review_file':str(OUTPUT),'review_file_sha256':file_sha(OUTPUT),
      'reviewed_full_bodies':60,'source_body_characters':sum(len(d['body']) for d in docs),
      'ids_first':'body-v7-plain-0041','ids_last':'body-v7-plain-0100','decisions':dict(Counter(r['decision'] for r in receipts)),
      'by_grade_decision':dict(Counter(f"G{r['grade']}/{r['decision']}" for r in receipts)),
      'scope_counts':dict(Counter(r['artifact_scope'] for r in receipts)),'fragments':0,
      'scope_limit':'complete event narratives, not a claim every work is a long high-grade composition or national curriculum standard',
      'all_issue_quotes_verified':True,'all_receipt_protocols_valid':True,'source_sha_unchanged':file_sha(SOURCE)==SOURCE_SHA,
      'body_edits_performed':0,'teacher_calls_performed':0,'student_training_performed':False,
      'training_ready':False,'deployment':False,'script_sha256':file_sha(__file__)}
    target=OUTPUT.with_suffix('.manifest.json');assert not target.exists();target.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=='__main__':build()
