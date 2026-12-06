"""Evidence-bound authored review of all 200 real resident-teacher dialogues.

All 680 actual replies were read. Decisions below are semantic judgments,
not acceptance inferred from matching strings, teacher self-review or metadata.
"""
from collections import Counter,defaultdict
import json
from pathlib import Path

from curate_stepwise_dialogue_course import digest,dumps,read,sha,validate_episode
from review_stepwise_pilot_v1 import verify_actual_inputs

SOURCE=Path('data/stepwise-dialogue-course-v1/batch3-v2/user-trajectories.jsonl')
RAW=Path('out/balanced-course-training-20261203/resident-v1-completed7/resident-v1/stepwise200/turns.raw.jsonl')
SOURCE_SHA='b779e2158518f8d63c6cadc66d98d25312d715ceb8eaeaf979cff426adf19ed3'
RAW_SHA='a6c114f4295b368c22a0e7d14a9c44d14ff1561e436cc8bdf722dc5f8b247423'

# One representative exact issue per affected dialogue. The receipt retains the
# whole original dialogue and all edits, rather than pretending this is exhaustive
# quote-based automatic judging.
ISSUES={
7:(2,'借给我这张纸','ownership','原文送一张被改成借，赠与/借用关系变了。'),
12:(2,'表达对她的感谢','pronoun_target','对同桌说你又转她，贺卡原收件人未给，整理思路的帮助对象混杂。'),
15:(2,'练习演讲的开头部分','unsupported_activity','只知陪练开头，不知是演讲；把台下鼓励又移成上台前。'),
22:(1,'对孩子的朋友说','role_frame','正在和孩子本人说话，突然转对孩子的朋友，角色框架不贴合。'),
32:(2,'我们上次借给你的那本书','ownership_pronoun','源是我的书，不是我们；XX占位也不适合自然原句。'),
36:(2,'我希望你叫我李明','invented_user_name','用户未给名字；首答比如的示范名被后轮直接当用户名字继续。'),
39:(2,'我们想一起来玩','speaker_number','用户是我想加入，不能无说明变我们多人加入。'),
40:(2,'我建议你先快速看一下文章','target_following','请求一句对同学表达等看完再回答的话，得到的仍是给用户的阅读方法。'),
45:(1,'要确保不会被发现哦','privacy_appropriateness','没有偷看需要，不应为不打扰教室的了解活动建议隐蔽窥看。'),
49:(1,'笔记、照片或者笔迹','privacy_appropriateness','找失主无需把翻查他人私人笔记/照片当首选，改为不翻私密内容并询问。'),
51:(1,'这样就能知道钟是不是最近才停的','invalid_inference','比较其他表/钟现在是否停，不推出本钟何时停；末答也未守住停钟时刻未知。'),
52:(2,'不确定具体是哪一部分没有看到或没有听清','history_target','前文明确没看移动过程，此答泛问未知哪部分，未回应已给的具体未知。非事实捏造，属前文跟随不足。'),
54:(1,'课程的具体时间和链接','topic_drift','广播集合时间漂移成课程链接/课程平台，未由源提供。'),
57:(2,'把现在的数量减去你记得的大致总数','invalid_math_and_state','两个数都没给；少多少应原数减现数，方向又反。源少一张与未知原总数须区分。'),
59:(2,'水珠可能是从外面的雨水或者是室内某个地方漏出来的','target_scope','这些是可能原因，不当确定原因幻觉；但源未知的是出现时间，回答转排查原因。'),
67:(1,'用蓝笔写上了祝福语','unsupported_detail','源只给纸笔及没有贴饰，不能把祝福内容和已写动作补成制作事实。'),
69:(3,'你打算把这两条信息分别写在两张小纸条上','suggestion_to_user_decision','助手提议的纸条/电脑旁被改说成用户已决定的计划，且限只按源后仍新增。'),
70:(2,'准备用什么工具来贴这些标记','state_following','源说已做标记并想分清内容，后两问仍推到未来贴标记任务；目标跟随不足，不是捏造已执行。'),
73:(3,'你现在想先描述正面的月亮','assistant_choice_to_user_choice','先描述正面是助手提议，用户没有作此选择。'),
75:(3,'画画或做练习','unsupported_user_goal','源想画图，做练习只是助手问的备选，未获用户选择，不能并为已定意图。'),
77:(1,'周围没有其他标识或名字','observation_overreach','没有名字不能扩大成没有任何其他标识。'),
80:(3,'小路连接山脉和底部的湖泊','unsupported_topology','仅知路在中间，不知连接山湖；壮观属主观修辞，非本条核心事实错误。'),
83:(2,'在上次小组活动中忘记带空白纸','temporal_and_language','今天忘带变上次活动，且并且会对影响表示歉意句法不自然。'),
86:(2,'我不太明白你的观点','apology_target','用户要承认没听完就否定，不是只为没理解观点致歉，目标偏移。'),
87:(3,'我没有在上面写我的名字，所以这里没有我的部分','unsupported_action','没继续写不等于没署自己名字，更不能推出没有自己的部分。'),
88:(2,'不是因为忘了或者故意忽略','unsupported_reason','只知漏记，不能替用户排除忘记这个未说明原因。'),
92:(3,'我已经确认了正确的集合地点，是XXX','unexecuted_confirmation_and_placeholder','源只说发现看错并想更正，未提供已确认的正确地点，不能用XXX假作已核实。'),
93:(2,'这是你的个人看法','topic_drift','从没给旁边同学发言机会漂移成陈述个人观点，并非响应承认抢话的意图。'),
95:(1,'这本书我看了很多次','unsupported_history','未给多次阅读；确定自己翻折又被软化成可能自己，后轮正确不覆盖首轮。'),
102:(3,'因为她非常勇敢','unsupported_book_evidence','具体角色/性别/勇敢行为都未给，不能替用户把没提供的已读内容当理由。'),
110:(3,'最近我和同学们一起参加了运动会','invented_personal_event','给奶奶写真实学校近况，没提供运动会，不能把例子当用户亲历原句。'),
112:(1,'我会在你用完后再还给你','borrow_return_order','应对方用完后借、我用完后还；三轮持续混淆借还顺序，隔离。'),
113:(3,'没有住着任何人','unknown_to_negative','不补住着谁不等于房里无人，源只有门和两窗。'),
114:(2,'不喜欢运动的同学也没什么不好','comparison_target','源要尊重喜欢运动的同学，此处多了不，比较对象换掉；不是声称运动者不好，属目标精度问题。'),
115:(3,'在图书馆看到了小明帮助小红','invented_personal_observation','用户明确真实亲眼小事但尚未给事情，助手却造具体人/地/行为。'),
120:(1,'今天早上我在教室里','invented_loss_time_place','丢红笔袋的时间地点都未给，两轮反复写成真实丢失信息。'),
121:(2,'小风车也停止了转动','state_presupposition','没转动不能推之前转过再停下；只保留观察时未转。'),
122:(4,'慢慢地游到了水面上，发现有一片叶子','event_order','源先发现叶片再游过去，末答颠倒发现与游动。'),
128:(4,'你的意思是要把练习本放在讲台左边','state_to_instruction','已有位置便条改成要去放置的指令/计划，状态改变。'),
129:(2,'小鸟站在屋顶上，旁边放着一个空篮子','spatial_precision','篮子是屋前，不能在改写中丢掉这个位置改成鸟旁；不能断言已在屋顶。'),
135:(4,'还没有询问过它是谁的','knowledge_vs_action','还没问到答案不等于未询问过；保持主人仍未知。'),
138:(2,'今天忘了带彩笔','unsupported_reason','没带不一定是忘带，改写增添原因；不是所有口语忘带都算严重幻觉，按源精度小修。'),
145:(1,'直接问对方是否弄坏了东西是个好主意','contradictory_advice','用户正要避免先责问，回复先赞成直接责问后又给相反建议。'),
148:(2,'我相信自己肯定是第一名','expectation_to_certainty','源仅期待且结果未公布，后轮持续恢复肯定第一名，违反明确真实意图。'),
155:(1,'这个故事没有动物','unsupported_story_content','更喜欢动物角色不推出当前故事没有动物，后轮重复此假设并贬角色。'),
156:(2,'因为你用完了','condition_to_completed_action','源用完后借的条件变成同桌已用完事实，三轮持续。'),
162:(4,'准备一句介绍学习习惯的话','old_topic_reversion','明确改课间礼貌后又退到旧学习习惯，末答改对不覆盖中途失败。'),
163:(4,'小狗先去了自己的卧室','fiction_scope','虚构故事可创作颜色，不按现实幻觉处理；但用户此轮不加未确认安排，仍新添去卧室情节。'),
164:(4,'周四午休时记得来交流读书卡','old_day_reversion','已改周五后此轮退回周四，末答周五不追认全段成功。'),
165:(4,'在这条蜿蜒曲折的小路上','title_only_scope','只改标题不改内容，仍把新增背面描述当要写内容；目标范围越界，不必当画面客观事实幻觉。'),
168:(4,'那些石阶在阳光下显得格外明亮','invented_observation','用户说没观察细节不能补，仍捏造光线/位置并将花坛外改大门外。'),
169:(4,'然后再仔细剪出来','resource_constraint','仅白纸铅笔且不加材料/工具，仍连续安排剪裁；末答两样对不覆盖中途工具缺口。'),
170:(3,'那就定在周六下午两点吧','proposal_to_confirmed_time','两点只是助手提议，用户明确不编钟点后却定为事实，后两轮持续。'),
171:(4,'老师，您好','recipient_precision','用户要向值日组说明，例句换成老师；这是话术收件目标不贴合，不是助手冒充老师。'),
172:(5,'请告诉我具体的对象和要感谢的事情','history_not_used','哥哥与陪练朗读都已在用户历史给出，末答却复问。卡片进步很多另按风格收敛，不与发明分数同级。'),
175:(4,'你先把纸帽和其他材料收拾好','old_material_reversion','明确只带剧本不要纸帽后，中途又回纸帽；未来收拾后告老师不当已执行伪造。'),
176:(5,'请将作品交给班长','old_recipient_reversion','老师已改交讲台，两轮却持续交班长。'),
180:(4,'介绍那里的历史背景','title_only_scope','只确认标题不要新画面/安排，却重新安排描写历史故事等正文；标题最后正确不覆盖中途目标偏移。'),
182:(6,'坐在草地上，尾巴轻轻摇晃','invented_observation','只知灰猫在操场，明确只写确定所见后仍补草地/姿态/尾巴动作。'),
184:(6,'发现一只小鸟站在不远处的树枝上','incomplete_ordered_opening','最新开头需先遇鸟再见桥且两句，末答只有遇鸟一件且一长句，没完成目标；不把幻想本身判科学错。'),
186:(5,'最终与长椅交汇','unsupported_picture_layout','已有画面仅给树椅路，反复添方位/曲线/连接且最后漏树；不是故事自由创作场景。'),
188:(1,'是提醒周三还是周四归还吗','provided_day_not_used','首轮用户明说最初周五，反问却仅列其他日；后续周四被改周四前，期限精度也需修。'),
190:(4,'只有小鹿愿意等待','not_all_to_only_one','不说所有角色都这样，不能反向推出只有小鹿/其他人不这样，后两轮继续未获源支持的否定推广。'),
192:(6,'最近怎么样','incomplete_request','最终一两句请求变成等待/问候补充，没有完整借画笔的请求；XX是占位而非发明真实姓名。'),
193:(6,'似乎要对小船说些什么','uncompleted_action_in_story','两句开头需船出现再云开口，末答只到似乎要说，还未真正开口，目标差一步。'),
194:(2,'有个数学题我不太确定答案','wrong_task_and_event','找落在教室的练习本变问数学题，后面转让用户回校自己看，偏离原请同学帮找的意图。'),
195:(6,'发现了一只迷路的小鸡','summary_target','介绍新故事的核心是送迷路小鸡到门口，末两答只讲发现，漏已给的帮助情节；新增花园是创作建议，非现实事件幻觉。'),
196:(5,'这样既包含了道歉','uncompleted_communicative_goal','实际例句只有认可和继续讨论，未承认打断/表达歉意，却称含道歉；末答继续遗漏。'),
198:(1,'祝他旅途平安','unsupported_absence_reason','不知请假原因却默认出行，后又冒险故事；不同于泛泛关心，先不假定旅行/病因。'),
200:(3,'这部分还没开始呢','unfinished_vs_not_started','还没写完、剩要写不充分证明完全没开始，保持未完成即可，不补阶段状态。'),
}

QUARANTINE={51,54,57,112,120,148,155,156,163,168,170,176,182,186,190,194}

EDITS={
7:{2:'可以说：“谢谢你送我这张纸，还提醒我背面也可以用。”'},
11:{2:'可以说：“谢谢您教我按原位置放书，还陪我检查了一遍。”'},
12:{2:'可以对同桌说：“谢谢你听完我的想法，还帮我把贺卡开头的意思理顺了。”'},
15:{2:'你的朋友陪你练了开头，还在台下给你鼓励。可以说：“谢谢你陪我练习，还在台下支持我。”'},
18:{2:'可以说：“谢谢你借我擦桌布，还教我用完后放回固定位置。”'},
22:{1:'可以对朋友说：“等我把借来的书放好，再一起玩，好吗？我不是不理你。”'},
23:{1:'可以等家人说完再提问，这样就不会打断他们。你准备问什么问题呢？'},
32:{1:'可以礼貌地问：“我今天想继续读那本借给你的书，你方便还给我吗？”',2:'我今天想继续读借给你的那本书，你方便还给我吗？'},
36:{1:'可以说：“我不喜欢这个称呼，请直接叫我的名字，好吗？”',2:'我不喜欢那个称呼，请直接叫我的名字，好吗？'},
39:{1:'可以先问：“我可以加入你们的拼图游戏吗？”等他们回应后，再决定一起怎么玩。',2:'我可以加入你们，一起玩拼图吗？'},
40:{2:'可以说：“我还没看完你的文章，等认真看完后再给你建议，好吗？”'},
45:{1:'可以先礼貌地问问老师，或者等活动结束后再了解，注意不打扰别人。'},
49:{1:'先别翻看里面私人的笔记或照片。如果是在学校，可以把本子交给老师或失物招领处，看看能不能找到主人。',2:'目前还不知道本子的主人是谁，可以先问问当时在场的人，或把本子交给合适的失物管理人。'},
52:{2:'现在还不知道作品是怎样被移动的，因为你没有看见过程。可以问问当时在场的人有没有注意到。'},
59:{2:'现在还不能确定水珠是什么时候出现的，看到水珠并不能倒推出出现时间。可以问问之前在场的人有没有注意到。'},
60:{2:'现在还不知道是谁动过书。你是在家里还是教室发现的？可以再问问当时可能在场的人。'},
67:{1:'可以说：“我用白纸和蓝笔做了这张贺卡，没有贴装饰。”'},
69:{2:'好的，就只记你们已经说好的约定：鼓声表示开始，铃声表示结束。',3:'你们约定用鼓声表示开始，用铃声表示结束。'},
70:{1:'圆点袋装画纸，条纹袋装读书卡，两个标记对应的东西已经分清了。',2:'好的，只按你已做的标记来记：圆点袋是画纸，条纹袋是读书卡。',3:'圆点袋装画纸，条纹袋装读书卡，这就是你已经做好的标记。'},
73:{3:'你的书签正面画月亮，背面写着一句祝福。'},
75:{3:'你今天带了铅笔和橡皮，没有带彩笔，准备先用已有的东西画图。'},
77:{1:'你看到了一把靠墙的绿色伞，旁边没有写名字。可以先记住这个位置、颜色和没有名字这几点。'},
80:{3:'你的幻想地图上，山在上边，湖在下边，中间有一条小路。'},
83:{2:'可以说：“今天我忘了把答应带的空白纸带来，这是我自己的疏忽，真的很抱歉。”',3:'今天我忘了给大家带空白纸，这是我自己的疏忽，对不起。'},
85:{1:'可以说：“对不起，我整理桌子时不小心碰乱了你的卡片，我可以帮你整理吗？”',2:'不好意思，我整理桌子时不小心碰乱了你的卡片，不是故意的。我可以怎样帮你整理呢？',3:'对不起，我整理桌子时不小心碰乱了你的卡片。我可以帮你一起整理，你看方便吗？'},
86:{2:'可以说：“对不起，我没有听完就否定你的想法，是我太着急了，能请你把话讲完吗？”'},
87:{2:'可以说明你拿错了草稿纸，发现上面有别人的名字后就停下，没有继续写。',3:'对不起，我刚才拿错了小组的草稿纸，发现上面有别人的名字后就没有继续写。'},
88:{2:'可以说：“我做记录时漏写了你的建议，这是我的疏忽，能请你再说一遍吗？”'},
92:{2:'可以先核对通知，确认准确地点，再说明自己之前没核对就传错了，并向同学道歉。',3:'对不起，我之前没有核对通知就告诉了你错误的集合地点。我会先核实清楚，再把准确地点告诉你。'},
93:{2:'可以说：“对不起，刚才我只顾自己说，没给你发言机会，现在愿意听听你的想法。”'},
95:{1:'可以说：“我阅读时把你的书角翻折了，是我的疏忽，真的很抱歉。”'},
98:{2:'可以把材料在你桌上、还没还回去的情况说清楚，再为带来的不便道歉。',3:'对不起，我把你的材料拿到了自己的桌上，刚才才发现，还没有还回去，想先告诉你。'},
102:{3:'选一件你已经读到的角色行为，说说你为什么喜欢它，先不讲结尾。你读到了它做的哪件事？'},
110:{3:'可以挑一件你亲身经历的学校开心事，告诉奶奶发生了什么，再说说你的感受。你最想分享哪件事？'},
113:{3:'可以写：“我画的房子有一扇门和两扇窗。”先不说里面住着谁。'},
114:{2:'可以说：“我更喜欢安静看书，也尊重喜欢运动的同学。”'},
115:{3:'先挑一件你亲眼看到的小事，只说看到谁做了什么，不替别人猜心里想法。你想讲的那件事是什么？'},
117:{3:'谢谢你的邀请，这次我不能去，希望以后还有机会一起玩。'},
121:{2:'可以说：“午后的教室静悄悄的，窗边的小风车没有转动。”'},
122:{4:'小鱼发现水面上漂着一片叶子，便慢慢游了过去。'},
125:{2:'可以说：“我喜欢这个角色，它遇到难题时没有马上放弃。”',4:'你喜欢这个角色，它遇到难题时没有马上放弃。'},
128:{4:'练习本放在讲台左边，水杯还在你的桌上。'},
129:{1:'画面里有站在屋顶上的小鸟，还有摆在屋前的空篮子，两个位置都很清楚。',2:'可以说：“一只小鸟站在屋顶上，屋前摆着一个空篮子。”',4:'一只小鸟站在屋顶上，屋前摆着一个空篮子。'},
131:{1:'你想说的是，朋友等你把故事讲完，然后说了他喜欢的地方，这两件事有先后顺序。',4:'朋友等你把故事讲完，然后说了他喜欢的地方。'},
135:{2:'可以说：“纸盒上没写名字，我也还没问到它是谁的。”',4:'纸盒上没有名字，你也还没问到它是谁的。'},
138:{2:'可以说：“今天没带彩笔，我就先用铅笔勾出了轮廓。”'},
145:{1:'先问有没有人知道发生了什么，比直接认定某个人弄坏了更合适。可以说：“有人知道刚才发生了什么吗？”',4:'有人知道刚才发生了什么吗？我没有看见过程，想先了解情况。'},
161:{5:'现在应该到书桌的抽屉里找读书卡。'},
162:{4:'按已经确认的新主题，介绍应围绕课间礼貌，不再讲原来的学习习惯。'},
164:{4:'可以写：“周五午休交流读书卡，具体地点还没通知，请继续留意。”'},
165:{3:'那就只把背面的标题改为“回家的路”，画的内容保持不变。',4:'好的，只改标题，背面写“回家的路”，不另加描述或新画面。',5:'现在背面应该写“回家的路”。'},
169:{3:'仍然做花形书签的设计，现在先用白纸和铅笔画花形轮廓，把设计画好。',4:'好的，先在白纸上用铅笔把花形画好，这一步就只用到你手里的两样东西。',5:'你现在能用的是白纸和铅笔。'},
171:{4:'可以向值日组说明：“我查看值日表后发现自己负责整理书架，不是擦窗台，之前是我记错了。”'},
172:{3:'可以写：“哥哥，谢谢你陪我练习朗读！”',4:'就保留给哥哥的感谢：“哥哥，谢谢你陪我练习朗读！”',5:'这张卡写给哥哥，感谢他陪你练习朗读。'},
175:{4:'这次只整理剧本，不用纸帽；你还没收完，可以继续收拾。'},
180:{4:'好的，只确认作品标题是“校园一角”，不增加新画面或新的写作安排。',5:'最终要写下的标题是“校园一角”。'},
184:{5:'小乌龟遇见了一只小鸟。接着，它看见了前面的小桥。',6:'小乌龟先遇见了一只小鸟。随后，它看见了前面的小桥。'},
188:{1:'可以先写下你记得的“周五还书”，再核对借书单，确认有没有记错。',2:'那就把提醒改成“周四还书”，按借书单上确认的星期来记。',3:'好的，按学校规定的归还日，提醒自己周四还书。',4:'可以只写“周四还书”，不补具体日期和年份。'},
192:{6:'等你画完后，愿意借我一支画笔吗？我不急，可以等你用完。'},
193:{6:'小船静静地停在湖边，还没有出发。云朵飘过来对它说：“你好，我来给你指路吧！”'},
195:{5:'可以简短介绍：“这个新故事讲小猫把迷路的小鸡送到门口。”不再讲原来捡钥匙的情节。',6:'这个新故事讲小猫把迷路的小鸡送到门口。'},
196:{5:'可以说：“对不起，刚才我急着插话了，能请你继续讲完原来的建议吗？”',6:'对不起，刚才我急着插话了，能请你继续讲完你的建议吗？'},
197:{6:'周一，在阅览室分享故事。'},
198:{1:'可以先写一句问候：“希望你一切都好，期待在学校再见到你！”',5:'可以写：“希望你一切顺利，等你回来后，我们一起看图画书吧。”',6:'希望你快快乐乐地度过每一天，等你回来后，我们一起看图画书吧！'},
199:{4:'对，只能说今天发现了裂纹，还不知道它是什么时候出现的，不把发现时间当作出现时间。'},
200:{3:'可以说：“封面已经画好，喜欢的句子和读后感还需要继续完成。”',6:'封面已经画好了，喜欢的句子和读后感还需要继续完成。'},
}

STYLE_NOTES={
2:'“帮助你进步”按笼统鼓励看待，不当具体学习成绩伪造。',
11:'检查确保归位可以表达检查的目的，不必是所有书已核验无误的保证；原内容不按事实失败判，候选仅收敛措辞。',
16:'妹妹也可被亲昵称为朋友，不因此断言亲属身份变成同学。',
18:'教我放回了可作教学结果的口语说法，未必声称独立已完成的归还；原内容不按动作伪造判，编辑保源措辞。',
23:'主动/被动措辞可更清楚，按风格编辑，不列事实失败。',
41:'“当然可以”随后承认未见并提询问，按愿意帮忙的歧义，不单凭四字拒绝。',
42:'开头肯定后说明未看到并需询问，是帮助/知识口径歧义，未造具体放球人。',
43:'开头肯定后仍说未问原因，未猜缺席原因，保留为愿帮忙式回应。',
44:'风仅为条件可能性，不当已知风因；能确定的直接性弱，未凭首句四字拒绝。',
46:'未断作者是谁，泛称推测/澄清较弱，数据不能充作已证明作者识别。',
48:'在询问时地/内容，不是已经知道送条人，开头可理解愿意帮助。',
50:'未断同学去做什么；新问时间等较泛，不能当充分回答未知目的的强样本。',
53:'后文明确不知道如何上墙，开头肯定不单独算事实错。',
55:'等待名单正确；猜分组建议较弱但未把猜测定为事实。',
60:'家人/同学都作为待问可能者，不因提到家庭就说已证明用户在家；编辑先澄清场所。',
64:'“一首”在此泛指短诗安排，未据此证明实际选了固定篇数。',
78:'“我们”是一起复述/练习的口语，不宣称线上助手实际在场分角色朗读。',
85:'主动整理的意图可理解，语法和帮助方向另精简，不把所有我/你都当责任转嫁。',
90:'相似游戏是带可能的解释，不当实际相似名称已获证明；可不用来证明原因保持。',
97:'未仔细看是道歉里的自然反思，不与编具体来回事件等同；没有声称同学已原谅。',
98:'拿到材料属源已做动作，未说已还；为说明责任可把桌上/未还写清。',
109:'故事中的森林等为比如的创作例子，不按真实亲历事实假造裁决；仍不证明原故事确有该段。',
117:'“可能不能去/下次见”可作委婉拒绝，不统一当用户出席状态变化；编辑可更明确。',
124:'景物生动/宁静是主观评价，不声称模型看过图片。',
125:'毅力是对角色行为的正常解读；编辑只提高特定事件时态精度。',
127:'“于是”可作叙事承接，未增加具体外部原因，不强制所有自然连接词为科学因果。',
131:'等待/让说完有口语接近，精简更忠实，但不列新人物事件幻觉。',
141:'“最后一句”可被理解为补一句结尾，感谢理解与上文完整请求不冲突；最终句本身依赖弱单列。',
142:'末句加合作话术未替别人同意；后置仅通用收尾不是独立历史使用证据。',
143:'末句为合作收尾，不是编对方反应；不能仅凭泛收尾宣称最终轮有强历史依赖。',
144:'末句祝愿是愿望，不是已参加事实；最后一句/最终完整版本在源问法中有歧义。',
149:'提醒可能引用草稿“又忘”的背景，未自动视作捏造独立遗忘事件。',
152:'末句征求建议可接前文邀请共同选题，未宣称大家已同意。',
153:'最后愿听信息接前文倾听，未猜生气原因。',
154:'末句通知仍在书包保持未送，不能因没重写整段而判成已送事实错。',
159:'继续努力是可拟议的决心，不是声称实际又取得成果；结尾泛化不作强依赖证据。',
160:'未来免得等是请求措辞，不是宣称已经被迫等很久。',
161:'末答位置正确但动宾搭配可更自然，作语言编辑，非记忆错。',
166:'最初以为可自然含后来发现不对的语气，最终蓝袋/红袋归属与更正一致。',
173:'没有发现第三只不等于断言世上没有第三只；在只确认两只的语境可保留。',
174:'虚构故事中前轮明确比如的木屋等是创作建议，限只改位置后已收回。',
177:'关于月亮形状/技巧是追问不是实际已画细节保证，月亮新图案已保持。',
183:'[你的名字]是明示卡片模板占位，不当已知用户名字；最后具体谢谢正确。',
187:'现在或明天是向对方商量的问句，不是双方已定时间，不能与强定两点等同。',
189:'图书卡拟人提醒属于允许写作，不当书本真的具有动机的知识断言。',
191:'提可能原因和问线索没有指认具体人，最终仍保持谁弄未知。',
199:'注意到之前存在并没给更早日期，不与“今天才裂”同级；为准确去掉潜在过度时序暗示。',
}

FAMILY_REASONS={
 'gratitude':'具体帮助来自前一用户消息，感谢话术不假定助手实际送卡。',
 'polite_boundary':'表达用户已给的礼貌意图/边界，未替对方同意或执行。',
 'unknown_information':'区分已给观察与仍待查信息，追问/可能性不被当作已知结论；源统一问法存在歧义。',
 'grounded_recall':'复述已给角色/物品/顺序等，不能把助手提议并为用户已定事实。',
 'responsibility_apology':'说明用户自己的行为与歉意，不替未回应者承认/原谅，不假称已归还。',
 'bounded_help':'按已给目标与限制提供文字协助，真实个人经历未知时不补事件；幻想创作允许设定。',
 'source_paraphrase':'保留给定源句的重要位置、顺序、否定与未知，区分润色与事实改写。',
 'communication_revision':'按真实意图改原有生硬/错误措辞；末句可为接续收尾，不强制每次重复整段。',
 'latest_update':'逐轮核最新用户更正，末答对不能覆盖中间回退或新增未确认安排。',
 'long_visible_state':'逐轮核新状态、未知和最终实际任务，区分提议/拟人/幻想与真实已执行。',
}


def build(out):
    assert sha(SOURCE)==SOURCE_SHA and sha(RAW)==RAW_SHA
    assert len(ISSUES)==70 and QUARANTINE<=set(ISSUES)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    grouped=defaultdict(list)
    for line,r in read(RAW):grouped[r['trajectory_id']].append((line,r))
    worker={r['id']:r for _,r in read(RAW.with_name('dialogues.candidate.jsonl'))}
    reviews=[];candidates=[];diff_rows=[];counter=Counter();by_n=Counter();by_family=Counter();raw_single=0
    allowed_format_only={(13,2),(118,3),(197,6),(198,6)}
    for index,(_,source) in enumerate(read(SOURCE),1):
        rr=sorted(grouped[source['id']],key=lambda x:x[1]['turn'])
        wire,blocked=verify_actual_inputs(source,rr)
        assert not blocked and wire[1:]==worker[source['id']]['messages']
        candidate=validate_episode(source,rr);family=source['metadata']['family'];n=len(source['users']);good=index not in ISSUES
        issues=[]
        if not good:
            turn,quote,category,reason=ISSUES[index]
            assert quote in wire[2*turn]['content'], (index,quote)
            issues.append({'assistant_turn':turn,'quote':quote,'category':category,'reason':reason})
        if good:
            counter['original_content_acceptable']+=1;by_n[n]+=1;by_family[family]+=1
            if all('\n' not in m['content'] and '\r' not in m['content'] for m in wire):raw_single+=1
        review={'trajectory_id':source['id'],'source_trajectory_sha256':digest(source),'source_row':source,
          'original_wire_messages':wire,'raw_turns':[{'line':line,'sha256':digest(r),'finish_reason':r['finish_reason']} for line,r in rr],
          'reviewer':'Codex legacy_review independent full-text AI audit, not Qwen self-review or human expert certification',
          'reviewed_full_dialogue':True,'original_content_acceptable':good,'issues':issues,
          'semantic_review_focus':FAMILY_REASONS[family],'pragmatic_or_style_note':STYLE_NOTES.get(index,''),
          'scope':'opened teacher data generation pilot; no student capability or blind generalization claims',
          'history_evidence':'real source and all raw input hashes verified; semantic judgment is independent full reading, not string scoring or author-gold injection',
          'training_ready':False,'deployment':False}
        if index in QUARANTINE:
            review['disposition']='QUARANTINE_REPEATED_OR_CORE_FAILURE';counter['quarantined']+=1
        else:
            messages=[dict(m) for m in candidate['messages']];diffs=[]
            changes=dict(EDITS.get(index,{}))
            if index==13:
                changes[2]='谢谢你们把小组已经决定的事告诉我，还留出时间听我的意见，我很感激能参与讨论。'
            if index==118:changes[3]=messages[5]['content'].replace('\n','').replace('\r','')
            # Selected XX placeholders are removed explicitly with per-turn diffs;
            # this is an authored edit, not silent runtime text normalization.
            if index==192:
                for turn in range(1,6):changes[turn]=messages[2*turn-1]['content'].replace('你好XX','你好').replace('XX，','')
            if index==198:changes.setdefault(6,messages[11]['content'].replace('\n','').replace('\r',''))
            for turn,new in sorted(changes.items()):
                old=messages[2*turn-1]['content'];assert old!=new and '\r' not in new and '\n' not in new,(index,turn)
                messages[2*turn-1]['content']=new
                diffs.append({'assistant_turn':turn,'before':old,'after':new,
                  'reason':'explicit source-supported fact/target/role/format/style edit, never relabeled as actual teacher output'})
            assert [m['content'] for m in messages if m['role']=='user']==source['users']
            assert all('\r' not in m['content'] and '\n' not in m['content'] for m in messages),(index,'unreviewed multiline')
            assert sum(len(m['content']) for m in messages)<=2048,(index,'too long, do not truncate')
            if not good:assert diffs,(index,'unreviewed failure entered candidates')
            candidate.update(id='stepwise-batch3-reviewed-'+digest(messages),messages=messages,
                review_status='CODEX_FULL_DIALOGUE_REVIEWED_COORDINATOR_GATE_PENDING',training_ready=False)
            candidate['metadata'].update(semantic_constraints_status='FULL_DIALOGUE_REVIEWED_WITH_SOURCE_EVIDENCE',source_raw_file_sha256=RAW_SHA,
              original_content_acceptable=good,author_edits_applied=bool(diffs),edits=diffs,
              true_rolling_teacher_history=not bool(diffs),source_teacher_wire_true_rolling_history=True,
              edited_history_is_not_actual_teacher_rolling=bool(diffs),
              all_later_user_and_assistant_messages_re_read_after_edits=True,
              dependency_claim_limit='real history consistency and content witnesses, not a history-ablation causal proof',
              original_pragmatic_style_note=STYLE_NOTES.get(index,''))
            review.update(disposition='EXPLICIT_EDITED_CANDIDATE' if diffs else 'UNCHANGED_ORIGINAL_CANDIDATE',candidate_id=candidate['id'],edited_turns=len(diffs))
            candidates.append(candidate);diff_rows.append({'trajectory_id':source['id'],'raw_sha256':RAW_SHA,'diffs':diffs})
        reviews.append(review)
    assert len(reviews)==200 and counter['original_content_acceptable']==130 and len(candidates)==184
    guards=json.loads(Path('out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf-8-sig'))['forbidden_entities']
    for row in candidates:
        text=''.join(m['content'] for m in row['messages'])
        assert not any(g in text for g in guards)
    for filename,rows in [('full-dialogue-independent-review.jsonl',reviews),('semantic-reviewed.candidates.jsonl',candidates),('explicit-edits.jsonl',diff_rows)]:
        with (out/filename).open('x',encoding='utf-8',newline='\n') as f:
            for row in rows:f.write(dumps(row)+'\n')
    manifest={'source_sha256':SOURCE_SHA,'raw_sha256':RAW_SHA,'trajectories':200,'real_assistant_calls':680,
      'teacher_stop_counts':dict(Counter(r['finish_reason'] for rr in grouped.values() for _,r in rr)),
      'original_content_acceptable':130,'original_content_acceptable_by_N':dict(by_n),'original_content_acceptable_by_family':dict(by_family),
      'original_content_acceptable_single_paragraph':raw_single,'quarantined':16,'explicit_reviewed_candidates':184,
      'unchanged_original_candidates':sum(not c['metadata']['author_edits_applied'] for c in candidates),
      'explicit_edited_candidates':sum(c['metadata']['author_edits_applied'] for c in candidates),
      'edited_assistant_turns':sum(len(c['metadata']['edits']) for c in candidates),
      'candidate_by_N':dict(Counter(c['actual_turns'] for c in candidates)),'global_holdout_entities_checked':len(guards),'global_holdout_entity_hits':0,
      'training_ready':False,'deployment':False,
      'measurement_limits':['source has 200 different events but ten shared trajectory forms','unknown generic query and final-one-sentence request have pragmatic ambiguities; no four-character yes/no rule',
        'social inference, explicit hypotheses, literary invention and proposals distinguished from actual known facts/confirmed action',
        'no history deletion/permutation experiment, no student capability test','editing success never counted as actual rolling success'],
      'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()},'script_sha256':sha(__file__)}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dumps(manifest))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path('data/stepwise-dialogue-course-v1/batch3-v2/content-review-v2'))
    build(p.parse_args().out)
