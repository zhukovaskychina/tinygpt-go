import pathlib,json,hashlib,difflib,collections
B=pathlib.Path('data/balanced-writing-v1/body-batch-v12');P=B/'801-900-paired-review-input-v1/first50.paired-review.input.jsonl';F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();H=lambda s:hashlib.sha256(s.encode()).hexdigest()
assert F(P)=='4aa3aa267ebd876b3ac83102d858504fbe3db071fddf2b6c0d29fde059fc4db9';A=[json.loads(l) for l in P.read_text(encoding='utf-8').splitlines()];assert [x['sequence'] for x in A]==list(range(801,851))
N={
801:'明信片把留家爸爸说成盼您回来/等您回来，主客出行状态反了；修为盼我回家与爸爸一起画海。',
802:'同册改同系列不是同一本，且漏周日下午、擅加周五截止；恢复同册及约定时间，不编回复截止。',
803:'擅加我是三年级，把目标年级当身份；删年级，保预约时间/已登记/不便回复。',
804:'家长已知时间却改请求家长知悉，恢复已知状态，仍向成员提醒携带故事和铅笔。',
805:'虚构短笺目的/归位/添新作完整；不无据授予修改往届手稿许可，仅保查阅。',
806:'小路却说游到对岸，意象路线含混；改沿小路走到池塘边，保认真倾听的姐姐。',
807:'按面团和爸爸玩笑、收桌家务完整；轻按压扁可为夸张玩笑，不判物理矛盾。',
808:'雪厚薄/地上雪团/枝条和回路完整，露珠似小手指是比喻。',
809:'午睡帘开/穿袜抱被/杯子/摩擦声与轻声场面完整，睡醒取未读书自然扩展。',
810:'靠垫当小狗是小趣事，原文称突然实际变成；明确把靠垫当小狗的想象玩笑，不将孩子想象判成生物知识。',
811:'跨砖/人多恢复步子和姑姑神态连贯；松手是动作，不因担忧假想风险另设门。',
812:'小杰按三楼却我按五楼后才道别，且原安排本次他按下回我按；改三楼停时道别并保下次轮我，位置状态清楚。',
813:'围栏所见长颈鹿远近/花纹/腿与惊叹声完整，无需把想象塔和柱当动物科学定义。',
814:'餐盒分格外形/用餐/请妈妈清洗晾好完整，场景可家中用午饭。',
815:'整衣领/碰鼻尖/痒躲/手牵手出门连贯。',
816:'唱名字示例却只有呜溜及ASCII闭引号；改李小明拉音的实际示例并配引号。',
817:'图案朝下却显船、四角直接拼一起混淆；改图案向上先边框再内片，保拼图外形和同一只船。',
818:'帐篷/垫书/轻讲与老师经过的整体场面齐；书香是修辞。',
819:'先大纸却直接手印落墙略省略；明确贴在墙上的大白纸，保按印和洗净后认图。',
820:'同桌人在桌上转圈语病，未拼完小方块与下次来我家续拼地点关系不清；改桌边、未补一角、下次再来这里续拼。',
821:'小云发现挡光后移开看彩瓦连贯，太阳会画是明确童话。',
822:'面滑/爸爸示范/先小口后继续练完整；筷尖碰碗是个人动作，非普遍教程金标。',
823:'借长耳听风编故事/傍晚归还完整，仅配对ASCII闭引号。',
824:'我问自己的手却说你的手，人称错；泡泡被放皂盒指代混，恢复香皂搓泡后放盒。',
825:'问弟弟帮忙/同意等待/扣好拉平穿鞋完整；纽扣咔哒可为作者拟声，不断言只能按扣。',
826:'趴玻璃眼神亮/不停叫唤非梗概所给，改读者想象与猜测，保同雪不同需要和感受的比较。',
827:'小熊放低篮子/刺猬自己选与推荐/个人联想齐，没有假逐字原文。',
828:'老师听争执/从头讲/问双方/我平静连贯；回想看见同桌表情可脑中画面不当现场证据。',
829:'检录处名单号码/队列/远处加油和等待整体可用，冲向起跑线是期盼比喻，不自动套官方竞赛规则门。',
830:'手机又拿起另一首语病、歌词ASCII闭引号，局部改选歌曲及配对引号；家人生日唱短歌词属既有课程内部虚构场景。',
831:'栏边看近松远雾/红瓦/桥显露连贯，家人轻声回应一致。',
832:'家乡集市竹筐/早点热气/花布/叫卖铃声完整，白烟指蒸汽俗称不做科学否定。',
833:'拿盐罐却往汤撒清水容器动作错，改量杯倒水；我和爸爸都选淡口，后向爸爸确认不构错角色。',
834:'笔袋分隔/拉链/文具取放完整；布面像硬纸是比喻可用，没把未给每条卡细节当硬门。',
835:'伙伴开场/听我接想象/再回应完整，故事里飞狗和蓝星已明确共编。',
836:'初冬坡路枯草/树枝屋顶/背空筐与夕阳层次完整；空筐有一点水不等于装了货。',
837:'开头明明白亮语病、紧袖却断尺码大、领到后仍在队中轮离开含混；修小尺码及领后在旁整理再离开。',
838:'走到尽头玻璃墙又继续往前稍含混，改走到一面玻璃墙旁；大叶蕨芽/高低绿意保留，不强设植物种类百科证据门。',
839:'颠球却稳稳立半空忽高忽低，改有节奏弹起落下；先塞袋再擦再塞重复省略，改先擦后入套。',
840:'叹号颜色/重逢快乐与句末站稳是幻想表达，没给写句步骤可童话省略，不判物理错。',
841:'慢讲等待/目光/说完后回应完整，仅两处ASCII闭引号配对。',
842:'袖管/袖口袋/贴心口位置相互错乱，普通话未清楚解释原方言且结尾手里蓝褂未引入；涉及多段故事/解释重构，本批隔离，不替造新外公回忆。',
843:'透过泳镜看自己张嘴的视线不成立、外部世界干燥错误、练习忽比赛；改手掌气泡/眼周感受/练习，保原物品和下水经历，不虚称专家护具认证。',
844:'本写下月圈日又翻回显示圈不连贯；改圈本月、翻下月后回本月可见圈。百多页可多年台历，不凭典型形状硬判不存在。',
845:'夹子夹口弹簧/最后空闲红夹/夹手帕认红点完整；彩衣灰扑扑为外观描写不当颜色恒定事实题。',
846:'题目写第一次当队长的同学，正文全篇写我自己、缺观察该同学，核心写人对象错，改全篇或任务改类才可用，本批隔离。',
847:'抱篮球却踢射球门/网窝混两项运动，朋友被称进球实际小杰射门、朋友助攻；多处运动与角色冲突隔离。',
848:'包好生粽直接末盆热气未交代煮，补待大人煮熟的正常转换；我包/放米可为虚构拓展，宽题不强套只放米卡。',
849:'正文是画里的小马带乐乐奇旅，不是小马自己做梦；正文可作完整童话，显式改最终自然题名匹配当前故事，原卡未全落实不冒原任务成功。',
850:'开头书桌家中采访父母，末忽回家路，改收好采访单时；手指比划到毛线可以此前取绳省略，爸爸戴老花镜不凭人物年纪臆判错。'
}
C={
801:[('希望您快点回来。等您回来了，我们一起去海边，您教我画大海，好不好？','盼着我早点回家，到时我们一起把这里的大海画下来，好不好？')],
802:[('一本同系列的画册','一本和你那本相同的画册'),('在这个周日下午一起来我家画画','在这个周日下午一起画画'),('请一定在周五前回复我','请回复我')],
803:[('我是三年级的小禾。','我是小禾。')],
804:[('请各位家长知悉本次活动时间，并协助孩子做好准备。','家长们已经知道本次活动时间，请大家提前准备好要带的物品。')],
805:[('若需查阅或修改','若需查阅')],
806:[('这样就能游到对岸啦','这样就能走到池塘边啦')],
810:[('我家那个靠垫，昨晚突然变成了一只睡着的小狗！','昨晚我把家里的靠垫当成一只睡着的小狗，还轻轻叫了它一声！')],
812:[('轮到我时，我轻轻按下五楼。绿灯亮起，门缓缓打开，一阵凉风扑在脸上。我挥挥手，对小杰说：“明天见！”他也用力点点头，转身跑进了楼道。','电梯到了三楼，门缓缓打开，一阵凉风扑在脸上。我跟着家人向小杰挥挥手：“明天见！下次轮到我按。”他也用力点点头，和家人一起走进了楼道。')],
816:[('“呜——溜——"','“李——小——明——”')],
817:[('我先找出四个角，把它们拼在一起。接着，我把有波浪的那面朝下扣在桌上，把另一块凸起的边对准凹口，“咔哒”一声，它们就紧紧抱住了。这样翻来覆去地试，一只小船终于浮现在米白色的底板上，好像随时要出海呢。','我先把有图案的一面朝上，找出边角，沿着图案慢慢拼好外框。接着，我把一块凸起的边对准另一块的凹口，“咔哒”一声，它们就紧紧抱住了。这样一块块地试，一只小船终于出现在拼好的画面上，好像随时要出海呢。')],
819:[('手印稳稳地留在墙上','手印稳稳地留在贴上墙的大白纸上')],
820:[('在桌上转了一圈','在桌边转了一圈'),('一块还没拼完的蓝色小方块','城堡上一角还没补好的蓝色空位'),('这块留给你，下次你来我家，我们一起把它补全','这个位置留给你，下次我再来，我们一起把它补全')],
823:[('从前有一片会唱歌的叶子……"','从前有一片会唱歌的叶子……”')],
824:[('是不是你的手长大了','是不是我的手长大了'),('我把泡泡挤进掌心，又轻轻放回盒子里。','我用香皂搓出泡泡，再把香皂轻轻放回盒子里。')],
826:[('小猫在温暖的屋里，它趴在玻璃上，眼神亮晶晶的，好像只想安安静静地把雪花看清楚，享受这份安静。而小狗在冷冰冰的门外，它不停地叫唤，急着想钻进暖和的屋子去躲风雪。','梗概说小猫在屋里想看雪，小狗在门外希望早点进屋。我想象小猫趴在玻璃上，眼神亮晶晶的；也仿佛听见小狗在门外招呼，猜它或许有点冷，有点着急。')],
830:[('又拿起另一首','又选了另一首'),('祝你生日快乐……"','祝你生日快乐……”')],
833:[('拿起盐罐子，又往锅里撒了一点点清水','拿起量杯，往锅里倒了一点点清水')],
837:[('明明白亮','明明亮亮'),('显然这尺码对他来说还是大了些','看来这尺码对他来说还是小了些'),('我站在队伍中段，看着眼前这一排排等待的身影','我站在一旁整理袋子，看着眼前这一排排等待的身影'),('终于轮到我离开。','收好衣服后，我准备离开。')],
838:[('走到尽头，我停下脚步','走到一面玻璃墙旁，我停下脚步')],
839:[('终于稳稳地立在了半空中。它忽高忽低','渐渐有节奏地弹起落下。它忽高忽低'),('练习结束，我把球拍放回球袋，抽出纸巾仔细擦拭拍面上的灰尘和汗渍。','练习结束，我先抽出纸巾，仔细擦拭拍面上的灰尘和汗渍。')],
841:[('膝盖好疼……"','膝盖好疼……”'),('然后我就看见一只蝴蝶……"','然后我就看见一只蝴蝶……”')],
843:[('只有镜子里的世界是干燥而明亮的。透过镜片，我看见自己在水下张大的嘴巴，又看见远处池壁上缓缓飘过的气泡','眼睛周围没有了水花的打扰，看东西也清楚了些。透过镜片，我看见自己伸向前方的手，又看见远处池壁上缓缓飘过的气泡'),('比赛结束','练习结束')],
844:[('在日历上圈出了下个月的十五号','在日历上圈出了本月的十五号'),('我特意把那一页翻到最前面，又小心翼翼地翻回去','我特意翻到下个月看了一眼，又小心翼翼地翻回本月')],
848:[('看着这一盆热气腾腾的粽子','等大人把粽子煮熟后，看着这一盆热气腾腾的粽子')],
850:[('回家的路上，夕阳把影子拉得很长。','收好采访单时，夕阳把桌边的影子拉得很长。')]
}
Q={849:'请写一篇《画里的小马带乐乐去山谷》的原创童话。'};holds={842,846,847};assert len(C)==25 and len(Q)==1 and len(N)==50
R=[];E=[]
for x in A:
 k=x['sequence'];before=x['body_raw'];q0=x['question'];assert H(before)==x['body_raw_sha256'] and H(q0)==x['question_sha256'];d='quarantine' if k in holds else 'minor' if k in C or k in Q else 'accept'
 R.append(dict(sequence=k,parent_document_id=x['parent_document_id'],question=q0,question_sha256=H(q0),body_raw=before,body_raw_sha256=H(before),derived_single_paragraph_sha256=x['derived_single_paragraph_sha256'],decision=d,reason=N[k],full_original_input=x,actual_entire_body_question_card_read=True,reviewer='root AI independent of teacher prose and card/query author; not human/blind',source_card_all_details_pass=None,source_file=str(P),source_sha256=F(P),training_ready=False,deployment=False,new_parent_count=0))
 if d!='minor':continue
 after=before;ops=[]
 for old,new in C.get(k,[]):
  assert after.count(old)==1,(k,old,after.count(old));after=after.replace(old,new,1);ops.append(dict(before=old,after=new))
 s=after
 for op in reversed(ops):assert s.count(op['after'])==1;s=s.replace(op['after'],op['before'],1)
 assert s==before;q=Q.get(k,q0);flat=''.join(after.splitlines());assert not any(t in q+after for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
 E.append(dict(sequence=k,parent_document_id=x['parent_document_id'],question=q,question_sha256=H(q),question_before=q0,question_before_sha256=H(q0),question_operations=[] if q==q0 else [dict(before=q0,after=q)],body_raw=after,body_raw_sha256=H(after),body_before_raw=before,body_before_raw_sha256=H(before),derived_single_paragraph_body=flat,derived_single_paragraph_sha256=H(flat),operations=ops,original_to_current_full_diff=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='teacher original',tofile='root editorial candidate')),full_source_input=x,source_file=str(P),source_sha256=F(P),reason=N[k],source_card_all_details_pass=False if k==849 else None,editor='root AI; not independent approver',origin='explicit editorial body/question; not teacher original or new parent',independent_editorial_review_pass=False,training_ready=False,deployment=False,new_parent_count=0))
D=B/'801-850-root-joint-independent-v1';D.mkdir();p=D/'reviews.actual50.joint.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in R),encoding='utf-8');ED=B/'801-850-root-editor26-v1';ED.mkdir();ep=ED/'pairs.actual26.candidate.jsonl';ep.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in E),encoding='utf-8');m=dict(actual_full_read=50,decisions=dict(collections.Counter(x['decision'] for x in R)),receipt_sha256=F(p),source_sha256=F(P),editorial_rows=26,body_changes=25,question_only_changes=1,editorial_sha256=F(ep),quarantined=list(sorted(holds)),non_editor_review_pending=True,new_parents=0,training_ready=False,deployment=False);(D/'summary.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(m,ensure_ascii=False))
