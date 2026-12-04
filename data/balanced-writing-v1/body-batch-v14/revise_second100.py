import csv,json,pathlib
B=pathlib.Path(__file__).parent
r=list(csv.DictReader((B/'cards.1301-1400.authored.tsv').open(encoding='utf8'),delimiter='\t'))
C={
1305:('我走完最后一小段',None,'title_state_alignment'),
1317:('上课前的窗台',None,'title_time_alignment'),
1319:('系住窗帘的布带','窗帘旁一条浅色布带，两端有同色小环，拉拢帘布后绕在中间，窗边便空出一片光。我在家人旁边看打好与解开后的形状，写柔软布面、褶皱和房间里熟悉的变化。','replace_same_jump_rope_specific_task'),
1320:('装过鸡蛋的纸托','家人取完鸡蛋，把干净纸托留给我观察，凹格排成几行，边缘有粗细不同的纸纹。我轻放一只小纸球进去再拿出，画下眼前的起伏，写普通包装也能引起的好奇。','replace_same_wet_dry_stone_observation'),
1321:('家里一只浅蓝搪瓷盆','家里浅蓝搪瓷盆有一道深色卷边，盆底画着简单小花。家人装水洗毛巾时图案在水下轻晃，倒去水后又清楚，我站旁边看，写颜色、圆边与水面前后的样子。','replace_same_paper_lampshade_on_off'),
1334:('我喜欢的角色不站在中间','我读一个原创故事：小动物演出时，小狐狸一直在旁边递道具，结束时才与大家一起走到前面。我想说为什么会注意这个角色，也理解有人更爱看主角，用已有行动说明选择。','replace_exact_first_drawing_kept_plot'),
1337:('看球时给两边鼓掌的爸爸','和爸爸看一场校园友谊球赛，熟悉的同学得分他鼓掌，对方配合精彩时也笑着拍手。我问他最喜欢哪一段，他比画刚才的传球，写投入比赛又愿意欣赏不同表现的样子。','replace_same_taste_then_consult_family_plot'),
1343:('清晨醒来的露营地','家人陪我在正规营地住一晚，早晨走出帐篷，近处有人折椅，远处水龙头旁排着等洗漱的人。树梢亮起来，几顶帐篷陆续打开，写固定站位看营地渐渐醒来的层次。','replace_same_oilseed_field_spring_view'),
1349:('一张我画的转角指路卡','家人在院里办虚构小画展，我画一张转角指路卡，箭头旁加上门和小树的简图。摆好后从来路看它，发现图案远近大小不同，写纸面布局与别人走近时的实际观看。','replace_same_fish_house_bookmark_use'),
1362:('隔着屏幕吃了一顿节日饭','节日和远方亲友视频，我们把手机立稳在桌边，互相介绍今天的一道家常菜。对方一时听不清，我凑近再说慢些，两边举杯打招呼，写隔着屏幕仍在同吃一顿饭的感受。','replace_same_record_greetings_keep_laugh_plot'),
1377:('也会在猜词时卡住的老师','班级联欢用动作猜日常活动，一个同学作刷牙的样子，老师先猜成洗脸，请他再做一遍才猜中。大家笑过，他也模仿一次，写老师在游戏里肯承认没看清、愿意再试的样子。','replace_same_teacher_unknown_plant_lookup'),
1380:('渡口岸边涨落的一排小浪','家人陪我在有栏岸边等渡船，远处船开动后，几道小浪先后推到台阶边，又慢慢退下。浮着的一片叶上下晃，我从叶子望向水面，写等待中一阵来到又消散的变化。','replace_same_boat_approach_pass_wave_plot'),
1387:('我围上家里的小围裙','这条围裙前面有一个宽口袋，颈带已由家人调到适合我的位置。我帮摆洗净的小碗时穿上，收工后将口袋里折好的纸取出，写布面、系带与参与家务的具体感觉。','replace_same_handwriting_notebook_progress'),
1388:('门口的长柄鞋拔','门边长柄鞋拔顶端有小孔，弯弯的一面光滑。家人坐稳穿鞋时把它放在后跟与鞋之间，穿好抽出挂回原处，我在旁观察，写形状、使用次序和每天出门的熟悉声音。','replace_same_folded_chessboard_usage'),
1390:('一只缝着彩边的小荷包','家里有只彩边小荷包，绳结拉拢后布口皱起，松开能看见内衬。我放入自己剪的小纸花，拿给家人看再取出，写外形、开合与一个普通小物带来的摆弄乐趣。','replace_same_foldable_seat_pad'),
1392:('家里用来压纸的小木块','窗边桌上有块家人磨平边角的小木块，上面画着我编的小脸。写字时放在纸边，拿开后能看见原来挡住的一段字，我写木纹、分量感与这张小脸陪伴自己的样子。','replace_same_postcard_layout_and_family_note')}
ed=[]
for i,x in enumerate(r,1301):
 if i not in C:continue
 title,brief,why=C[i];y=dict(x,title=title,content_brief=brief or x['content_brief']);assert 40<=len(y['content_brief'])<=90
 ed.append(dict(sequence=i,before=x,after=y,reason=why,author_not_independent_review=True));r[i-1301]=y
with (B/'cards.1301-1400.revised-v1.tsv').open('x',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=r[0].keys(),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(r)
with (B/'1301-1400.bounded-revisions.actual16.jsonl').open('x',encoding='utf8') as f:
 for x in ed:f.write(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n')
assert len(ed)==16
