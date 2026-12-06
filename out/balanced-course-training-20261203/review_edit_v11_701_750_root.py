import json,pathlib,hashlib,difflib,collections
B=pathlib.Path('data/balanced-writing-v1/body-batch-v11');P=B/'701-800-paired-review-input-v1/first50.paired-review.input.jsonl'
F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();H=lambda s:hashlib.sha256(s.encode()).hexdigest()
assert F(P)=='ad93e3a929ed2c3ffafe41e139d7bee81753da6e8cd685ccf84fd399845409c0'
A=[json.loads(l) for l in P.read_text(encoding='utf-8').splitlines()];assert [x['sequence'] for x in A]==list(range(701,751))
N={
701:'问候卡受众、奶奶小住、小葱新叶、周末盼见、署名日期齐；保留原段落。',
702:'六桌垫两筐、已归还擦净指定架、管理员和落款准确；今日相对署名日期一致。',
703:'文书擅加五年级3班和2024年份，与显式字段合同不符；删未给班号及年份，保申请/试读修改/请回复。',
704:'邀请时间地点半小时家长陪同、能否来回复齐；未假称老师已答应。',
705:'搬城、班刊往事、家长允许通信、祝愿齐；仅去掉未给2024年，不删普通虚构回忆。',
706:'橘皮兔耳、两人小玩笑与分食橘子清楚，不把举耳幻想当事实错误。',
707:'桌面、水杯、脚步、排队洗手到午饭场面连续；哥哥们跑步是普通虚构扩展。',
708:'坡下视点、近花远花、蝴蝶树边连贯，颜色和景物扩展可用。',
709:'门厅屋外雨声、收伞水珠、屋内说话有层次；新增老师持作业本属虚构细节。',
710:'哥哥声线变化/玩偶/邀请我选角色相接，无需把所有故事台词当已有篇目引文。',
711:'爷爷抹糖纸、两图案比较收盒动作完整；喝酸奶不排斥此前吃糖。',
712:'伸出右指已泄答案却说左边才正确；换角色后仍爸爸猜，与梗概冲突。修为背后猜藏指、揭晓及我猜爸爸，保洗手吃饭结尾。',
713:'雨衣水珠到回家滴答声完整；肩膀凉属感受，不增物理硬门，妈妈未代脱不阻 broad Q。',
714:'新同学笑着展示自己画的小猫、招呼同伴齐，眼神声音与友好状态连贯。',
715:'水壶外形/使用/收回完整；上午温水课间变凉合理，听不见小鸭是拟人略拗口而非事实错。',
716:'节日小路全景和邻里交谈连贯，虚构装饰水果与气球不需额外现实证据。',
717:'在前面打结后转过身不等于将围裙穿正；改明确把围裙转回穿正并理带。',
718:'透明直尺看纸线、按尺画墙、收笔袋完整，墙是画中线条无真假混淆。',
719:'找椅子时眼盯地面、角落贴纸即坐上去略歧义；明确看椅背图案、找到有鱼椅子。属清楚化编辑非不可能证明。',
720:'小包往下一压未清楚腾出旁边空位；明确挪到自己腿边，保邀坐和共看插图。',
721:'已落脚边却说接住；改弯腰捡起再回抛。触感和收袋可用。',
722:'让座后新视角画作、告诉外公、亲切反应完整，桌挡视线在虚构室内可成立。',
723:'夹课本可随课本放书包，未拿给同学与仍在夹层不构硬矛盾；害羞/遗憾/明日打算成立。',
724:'光秃秃枝头与仍有几大叶冲突，改稀疏枝叶；树会转圈为童话不判物理失败。',
725:'拟人鞋哈欠后伸鞋带出门，蓝睡莲为虚构花景；不把每条卡细节都当完整Q硬门。',
726:'封面卷角、留翻页空间、折贴与试翻、小猫结尾完整；湿饼干比喻不是科学因果。',
727:'给定梗概只支持画桌/歇脚与轮用；高处、湿面、累睡、画云彩不应直接报已读事实。改基于给定需要的比较和明确想象，修这份石头量词。',
728:'门缝细节与惦记联想合Q；关严门就心意断过度绝对，改不容易听清但心意仍在的个人比较。',
729:'爸爸摆水果/面包、问我颜色、家人同吃连贯；端热碗可为别的早餐不强判没给即错。',
730:'已离教室走廊又推教室后门不合路线；篮球筐疑混装球筐，改走下楼梯和装篮球器材筐，不因假想安全增门。',
731:'书屋院景、坐垫、树下读书、窗里声音层次一致；亲属线装书是普通扩展。',
732:'分散到四排集合有声音/队伍变化；商量零食、老师哨子为场景细节。',
733:'雨后平缓开放山路、远近景和家人相互等候连贯；小跑两步不自动引入危险门。',
734:'第二个外号仍我给同桌，结尾却成两张画/两角色，角色链未铺清；改阿明为我的另一个人物取开心果，保双方玩笑/共创结尾。',
735:'想象屋的喜好与姨妈屋顶体验及未来邀请是虚构扩展，不当封闭梗概或未授现实活动判错。人物倾听主题可用。',
736:'排队人称已借新书、轮到我却再抽书，借书队列语义含混；改手捧准备借的书，保场面顺序。',
737:'同龄友人忽戴老花镜语体误植；去该处，补我先说担心语速，朋友再基于记录反馈，避免未讲担忧就一串分析替代安静陪伴。',
738:'图鉴话语断在因为并ASCII闭引号；修为比一比图中叶缘、不宣称已解释未知因果，保尚未找到相同叶子。',
739:'同学眼角皱纹描写老人语体，局部改耐心眼神；折船步骤未给全，不冒称可执行全教程。',
740:'轻松跑一圈、老师也喘、给同学空间和听感受一致；粉笔灰/讲台普通细节非矛盾。',
741:'腕带实际爸爸编却夸你亲手做，改爸爸亲手给我做；奶奶/妈妈/爸爸同行无互斥，不删多家人。',
742:'轻塑料却沉甸甸与接住后自动回我掌心，改轻重量及同伴回抛；不增固定正确飞盘技术金标。',
743:'站起细声、停顿再清读、全班回应坐回完整；示例句为自创并非伪古诗。',
744:'全员没注意却爸爸明确目睹，改我以为大家没注意，保持叙述视角和爸爸反馈。',
745:'小纸鱼外形近看远看/风动/母亲扶正齐；冰凉和手工温度是物感与情感，不粗暴判矛盾。',
746:'标志桶形状触感/绕行路标/收场连贯，桶发呼声是拟人，塑料可涂漆不判材料必错。',
747:'词卡外形/排列/造句和收盒完整，第一组词仅排开非硬称已是正确句，后例星海明确想象。',
748:'叮铃已响同时铃未响，以及同桌阿土忽为对面，局部改上课铃刚响/身旁；移动桌与魔法铅笔属童话。',
749:'鞋面折痕草屑清理/再穿/运动回忆/松带通风一致；不因鞋帮托踝扩展判产品专业事实错。',
750:'海报争话到复述需求/分画路线活动完整，蓝笔没用不排斥先铅笔乱线；两画面可在同纸。'
}
C={
703:[('我是五年级（3）班的小禾。','我是小禾。'),('2024 年 7 月 7 日','7 月 7 日')],
705:[('2024 年 7 月 10 日','7 月 10 日')],
712:[('我把左手悄悄藏在身后，伸出右手食指晃了晃。爸爸眼睛盯着我的右手指，大声说：“是右边！”我忍不住笑出声，把左手也伸出来，原来藏的是左边呀！','我把两只小手藏在身后，悄悄伸出左手的一根手指，让爸爸猜是哪只手。爸爸想了想，大声说：“是右手！”我忍不住笑出声，把两只手伸到他面前：原来是左手呀！'),('轮到爸爸猜啦。他把我的两只手都盖住，猜了好几次都没猜对。','轮到我猜啦。爸爸也把手藏到身后，我猜了几次，有对的，也有错的。')],
717:[('然后才转过身去把带子理顺。','然后把围裙转回身前穿正，将背后的带子理顺。')],
719:[('眼睛盯着地面。终于，在角落发现了那张小鱼贴纸！我高兴地坐上去','眼睛看着椅背上的图案。终于，我发现了一张贴着小鱼的椅子！我高兴地坐到椅子上')],
720:[('把腿边的小包往下一压','把身旁的小包挪到自己腿边')],
721:[('小明接住后用力扔回','小明弯腰捡起后用力扔回')],
724:[('光秃秃的枝头','枝头稀疏的几片叶子')],
727:[('小兔站在高处，觉得石头平平的像张桌子，它想在上面画画，把云朵和彩虹都画下来，心里满是创作的期待。而小蛙蹲在河边，只看到石头湿漉漉的一面，它太累了，只想把它当个舒服的歇脚处，听听流水声就睡着了。原来，因为站的位置不一样，小兔眼里是五彩的画布，小蛙眼里却是安静的港湾。','小兔把平石当画桌，它需要一块能放画纸的平面；河边的小蛙把另一面当歇脚处，它需要一个能休息的地方。我想象小兔在上面画云朵，也想象小蛙歇脚时听着流水声。这些是我想到的画面，梗概并没有写出它们具体画了什么或听见什么。原来，因为需要不同，小兔眼里是方便画画的桌面，小蛙眼里却是安静的歇脚处。'),('这份小小的石头','这块小小的石头')],
728:[('如果门关得严严实实，声音就传不过去了，那份惦记也就断了。','如果门关得严严实实，小鼠也许不容易听清外面的招呼，虽然心里的惦记不会因此消失，我还是更喜欢留一道缝的做法。')],
730:[('推开教室后门，操场边的景象一下子热闹起来。','走下楼梯，经过操场时，眼前的景象一下子热闹起来。'),('沉重的篮球筐','装着篮球的器材筐')],
734:[('我也忍不住笑了，抓起笔在他那顶小草帽上画了个大大的红蝴蝶结。“那你也得有个新名字，”我指着他的鼻子，“看你刚才笑得那么开心，就叫‘开心果’怎么样？”','我也忍不住笑了，抓起笔在他那顶小草帽上画了个大大的红蝴蝶结。阿明又拿过我给自己画的另一张小人像，指着纸上咧嘴笑的模样说：“那你也得有个新名字，就叫‘开心果’怎么样？”'),('阿明愣了一下，随即拍着桌子大笑起来，笑声震得桌上的橡皮都跳了一下。“哈哈，这名字太准了！”他一边笑，一边在纸上飞快地写下“开心果”三个字，还特意在旁边画了两个小笑脸，“那下次谁不开心，我就用这个‘开心果’魔法治他。”','我拍着桌子笑了起来，笑声震得桌上的橡皮都跳了一下。“哈哈，这名字太准了！”我一边笑，一边在自己的画纸上写下“开心果”三个字，还特意在旁边画了两个小笑脸。阿明举着他的“草帽侠”，朝我眨了眨眼。')],
736:[('手里捧着刚借到的新书','手里捧着准备借的书')],
737:[('他戴上老花镜——虽然他才比我大两岁，动作却慢得像是在修补一件易碎的瓷器。','他比我大两岁，整理纸页的动作很轻。我看着那几张记录，终于先开了口：“我最怕一紧张就越说越快，后面又忘了停在哪里。”')],
738:[('“看这里，这种波浪边通常是因为……"','“我们先比一比图里的叶缘。”')],
739:[('林浩笑了，眼角的皱纹里藏着笑意。','林浩笑了笑，耐心地看着我，没有催促。')],
741:[('这可是你亲手做的礼物','这是爸爸亲手给你做的礼物')],
742:[('握在手里沉甸甸的，却又因为材质轻盈','握在手里轻轻的，因为材质轻盈'),('那一刻，飞盘在他掌心转了半圈，又乖乖地落回我的手中。','他调整好手势，又把飞盘轻轻抛了回来，我伸出双手接住。')],
744:[('大家都没注意到这个小插曲','我以为大家都没注意到这个小插曲')],
748:[('“叮铃铃——"蘑菇学校的下课铃还没响','“叮铃铃——”蘑菇学校的上课铃刚响'),('对对面的阿土说','对身旁的阿土说')]
}
assert set(N)==set(range(701,751));assert len(C)==20
R=[];E=[]
for x in A:
 k=x['sequence'];body=x['body_raw'];assert H(body)==x['body_raw_sha256'] and H(x['question'])==x['question_sha256']
 R.append(dict(sequence=k,parent_document_id=x['parent_document_id'],question=x['question'],question_sha256=H(x['question']),body_raw=body,body_raw_sha256=H(body),derived_single_paragraph_sha256=x['derived_single_paragraph_sha256'],decision='minor' if k in C else 'accept',reason=N[k],actual_entire_body_question_card_read=True,source_file=str(P),source_sha256=F(P),full_original_input=x,reviewer='root AI; independent of teacher prose and essay_scale source card/query author; not human or blind',source_card_all_details_pass=None,training_ready=False,deployment=False,new_parent_count=0))
 if k not in C:continue
 after=body;ops=[]
 for before,new in C[k]:
  assert after.count(before)==1,(k,before,after.count(before));after=after.replace(before,new,1);ops.append(dict(before=before,after=new))
 check=body
 for op in ops:check=check.replace(op['before'],op['after'],1)
 assert check==after
 rev=after
 for op in reversed(ops):assert rev.count(op['after'])==1;rev=rev.replace(op['after'],op['before'],1)
 assert rev==body
 flat=''.join(after.splitlines());assert not any(t in after+x['question'] for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
 E.append(dict(sequence=k,parent_document_id=x['parent_document_id'],question=x['question'],question_sha256=H(x['question']),body_raw=after,body_raw_sha256=H(after),derived_single_paragraph_body=flat,derived_single_paragraph_sha256=H(flat),body_before_raw=body,body_before_raw_sha256=H(body),operations=ops,original_to_current_full_diff=''.join(difflib.unified_diff(body.splitlines(keepends=True),after.splitlines(keepends=True),fromfile='teacher original',tofile='root editorial candidate')),source_file=str(P),source_sha256=F(P),full_source_input=x,reason=N[k],editor='root AI; cannot independently approve own edits',origin='explicit local editorial version; not teacher original or new work',independent_editorial_review_pass=False,training_ready=False,deployment=False,new_parent_count=0))
D=B/'701-750-root-joint-independent-v1';D.mkdir();rp=D/'reviews.actual50.joint.jsonl';rp.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in R),encoding='utf-8')
ED=B/'701-750-root-editor20-v1';ED.mkdir();ep=ED/'pairs.actual20.candidate.jsonl';ep.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in E),encoding='utf-8')
s=dict(actual_full_read=50,decisions=dict(collections.Counter(x['decision'] for x in R)),source_sha256=F(P),receipt_sha256=F(rp),edited_candidates_sha256=F(ep),edited_candidates=20,independent_editorial_review_pending=True,new_parents=0,formal_training_ready=0)
(D/'summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(s,ensure_ascii=False))
