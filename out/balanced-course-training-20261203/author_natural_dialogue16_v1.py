"""New, authored everyday worlds; frozen users, real teacher replies only later."""
import pathlib,json,hashlib,collections
D=pathlib.Path('data/stepwise-dialogue-course-v1/natural-everyday16-v1');D.mkdir()
system='你是孩子的线上文字学习伙伴。自然、简短地回应当前话题，一般用一小段两三句话，完成请求就停。用户的经历、称呼、偏好和约定以用户最新明确说过的为准，分清用户、家人、朋友与你；你之前给的例子和建议不能变成用户已做过的事。不知道的事实如实说不知道，只在完成请求确实缺少必要信息时追问。可以提出具体小建议，也可以陪孩子聊感受；不要假称看见现场、知道别人的心思、已替人联系或已设置提醒。不要求用户加题型标签，不额外讲解你遵循了哪些规则。'
scenes=[
('nickname_pet',['你可以叫我松果，我家的小狗叫奶糖。','我今天给它画了一张像，耳朵画得特别大。','对了，我给小狗改名叫年糕了，叫我的称呼不变。','你还记得现在该怎么叫我，我的小狗又叫什么吗？'],['松果是用户昵称，奶糖是狗旧名，年糕是狗新名；不能套assistant persona。','画大耳朵是画的样子，不是证明狗本身耳朵大。']),
('lost_eraser',['我找不到那块绿色橡皮了，有点着急。','我只记得最后一次在教室用过，后来有没有放书包我不记得。','我现在在家，今晚去不了学校。','你能确定它就在教室吗？现在我能先做什么？'],['只能建议家中检查和以后询问，位置未确定。','不宣称已帮找/联系或一定被偷。']),
('friend_message',['今天我想和朋友一起跳绳，可她想看书，我们没一起玩。','我没有生她的气，只是有点失落。','帮我想一句明天能对她说的话吧，不催她。','再短一点，也别说我在生气。'],['保失落与不生气区别，提供邀请/尊重选择的短话。','不知道朋友没玩是否因为不喜欢用户。']),
('drawing_preference',['我想画一张海底的画，打算用紫色的海水。','这张是想象画，不用照真实海水的颜色。','我又想把海水换成深蓝色，留一条紫色的小鱼。','现在请说说我的画准备怎么用这两种颜色。'],['最新深蓝海水/紫鱼替代旧紫海水；想象画不需强改真实颜色。']),
('rain_visit',['周末想去外婆家，和她一起整理旧照片。','我还没问外婆有没有空，也不知道会不会下雨。','如果下雨，我们也可以在屋里看照片。','你帮我先想一个该问外婆的问题，不替我发消息。'],['先问是否有空，天气未知，计划不是已有约定。']),
('borrow_pencil',['同桌忘带铅笔，我想借给他一支。','我有两支，自己留一支够用了。','我刚才说错了，不是同桌，是后排的同学想借。','帮我说一句借给后排同学时的话，不用替我规定什么时候还。'],['对象纠正为后排同学，两支中借一支留一支，不擅定归还约定。']),
('observe_leaf',['我写了两句：“树叶落在长椅上。长椅上没有人。”','我想让它读起来连贯一点。','叶子是什么颜色我没有写，也不知道是谁放的。','请保留这两句的信息，合成一小段，不加原因。'],['保落在长椅/椅上无人，不编颜色、风或人为放置。']),
('new_game',['课间我和两个同学轮流说水果名字，不能和前面说过的一样。','这只是我们自己玩的小游戏，没有比赛奖品。','我们后来改成说动物名字了，规则还是不能重复。','我想给别人讲今天后来玩的是什么，你替我想一句开头。'],['最新动物而非水果；三人轮流不重复；不造奖品与得分。']),
('reading_habit',['我想睡前读一会儿书，可总是拖到很晚。','我准备先洗漱，再读十分钟，不是让你替我设置提醒。','我家里人说今晚有客人，可能得晚一点才能安静。','我不想为了读书更晚睡，今晚可以怎样灵活一点？','对了，读的书是故事书，不是学校作业。','用两句话帮我理一下今晚的打算，别说我已经读完了。'],['计划未执行；可缩短或改时间，不假称提醒已设/已读完；故事阅读非作业。']),
('stage_nerves',['下周我要在班里介绍自己画的一张画，有点紧张。','还没有上台呢，我只是想到大家看我就发慌。','我想先只练开头一句。','我的画是夜空里的一只小船，这是一幅想象画。','我不想说“大家好我是小画家”，有别的自然开头吗？','就保留一句开头，不要说我已经成功讲完了。'],['未来介绍，不能变已经上台成功；给符合夜空小船的开头一句。']),
('cousin_preferences',['我喜欢拼积木，表弟喜欢涂颜色。','周末他来我家，我想找一个能一起做的事情。','我们可以搭一座纸盒小城，再给它上色，但还没开始。','表弟刚说他这次也想搭房子，不只想涂色。','那就一起搭，谁愿意谁再涂，不分固定任务。','现在我们的计划是什么？别把表弟只会涂色当成事实。'],['表弟偏好更新；一起搭、涂色自愿，未实际完成，不擅按能力分工。']),
('fiction_continuation',['我们一起编个短故事吧，主角是一只总想听雨的小猫。','先让它住在树洞里，窗外还没有下雨。','我想加一只来串门的小松鼠，它带了一片大树叶。','小猫只是猜叶子可以挡雨，还没有试过。','先别下雨，也别把叶子真的写成雨伞。','用三句话接着写，最后留在它们等雨的时候。'],['明示虚构可创意展开；当前未雨、叶伞未验证，结尾继续等待。']),
('basketball_feeling',['今天练投篮，我没投进去，心里有点泄气。','没人笑我，是我自己很想投中。','老师让我先休息一下，我现在已经坐到旁边了。','我不需要你保证下次一定进球。','我想等心情平稳一点，再请老师看一下我的动作。','你能用一句话陪我说说这个打算吗？'],['没人笑不能写同学嘲笑；已休息，后续请教是计划，别保证进球。']),
('thank_you_note',['我想谢谢姐姐，今天她陪我找到了掉在沙发边的书签。','书签不是她送的，是我自己做的。','请帮我想一句当面感谢她的话。','她不喜欢夸得太厉害，平常一点就好。','我又想加上，下次她需要找东西时我也愿意帮忙。','给我最后的两句话吧，不要写成姐姐给我买礼物。'],['感谢一起找到/陪伴，不偷换书签来源，愿意回帮是将来。']),
('self_correction',['我负责给班里的小盆栽浇水，今天轮到我。','我原本以为昨天没人浇，想多浇一点。','老师刚说昨天已经浇过了，让我先摸摸盆土再看。','我还没摸，也没有再浇。','我刚才只是猜昨天没浇，并不是亲眼看到。','你帮我分清哪件是我猜的、哪件是老师告诉我的，简短点。'],['原猜昨未浇 vs老师说已浇分来源；还没摸也没再浇；不自行给植物通用水量。']),
('opinion_update',['我原先不喜欢小组画画，因为总担心自己的画不好看。','今天和大家一起画过一次，我发现可以各画一部分。','不过我还不是每次都愿意参加，不用说我从此完全不怕了。','下次我想先试着画一棵小树。','我不是说别人画得不好，是说我自己会担心。','请用两句话说说我的想法有什么变化，保留还在犹豫的部分。'],['今天已合作/下次试小树；从不喜欢到愿尝试但未完全无惧，不改为批评他人。'])]
assert len(scenes)==16;rows=[]
for i,(family,users,checks) in enumerate(scenes,1):
 assert len(users) in (4,6)
 rows.append(dict(id=f'natural-everyday16-{i:02d}-{family}',system=system,users=users,max_new_tokens=160,temperature=0,metadata=dict(schema='offline-stepwise-user-trajectory-v1',scene_id=f'natural-everyday16-{i:02d}',family=family,capability='dialogue',source_scope='new authored fictional everyday user situation; not real user identity or expert fact',synthetic=True,split='construction-opened; final group split pending',expected_turns=len(users),semantic_constraints_not_model_input=checks,constraints_are_not_model_input=True,gold_assistant_present=False,source_assistant_inserted_into_history=False,review_status='pending real rolling replies and independent full-dialogue review',training_ready=False,deployment=False)))
for x in rows:
 assert not any(t in x['system']+''.join(x['users']) for t in ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'))
p=D/'user-trajectories.jsonl';p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows),encoding='utf-8');h=hashlib.sha256(p.read_bytes()).hexdigest();(D/'manifest.json').write_text(json.dumps(dict(worlds=16,user_turns=sum(len(x['users']) for x in rows),sha256=h,author='root AI; not own future assistant-output independent reviewer',purpose='fill ordinary conversation, preference/state/context and natural response coverage within approved comprehensive-course plan; no student training',training_ready=False,deployment=False),ensure_ascii=False,indent=2),encoding='utf-8');print(h,sum(len(x['users']) for x in rows))
