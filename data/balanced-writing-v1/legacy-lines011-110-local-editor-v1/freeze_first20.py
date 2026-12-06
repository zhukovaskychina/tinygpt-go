"""Local-only faithful proofreading, upload-source lines 11..30. Never uploads."""
import difflib,hashlib,json,re
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
BASE=ROOT/'data/balanced-writing-v1'
JOBS=BASE/'legacy-plain200-v4/frozen/jobs.upload.jsonl'
SOURCES=BASE/'legacy-plain200-v4/frozen/sources.local-only.jsonl'
EXPECTED='95634efadf01a918ac020db453365c1e5d5c38746f1ad0c672cb849a6a940505'
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def objsha(x):return sha(canon(x).encode())

# New prose is constrained to the original. Real-person name uncertainty is NOT guessed.
# Original fast-growing trees and non-optimistic endings are deliberately preserved.
EDITED={
11:'''春天的早晨，天气晴朗，蓝蓝的天空白云飘，小鸟在树上欢笑着唱歌。小鸟的歌声惊醒了小白兔。小白兔想：“外面的天气这么好，我去种树吧。”
小白兔就去种树了。小白兔走呀走，走了很久。小白兔看看上面，终于到山坡了。小白兔很高兴，小白兔就高兴地拿起铁锹，开始刨坑。它刨了一个大大的坑，就在山坡上选了一棵小树苗。小白兔一看，这棵树苗不直，不行！小白兔又选了一棵树苗，这棵树苗不直，不行！不行！小白兔又选了一棵树苗，小白兔看着这棵很直很直。小白兔说：“就这棵吧。”
小白兔把这棵树苗放进坑里，小白兔把土埋上，再给小树浇水。小白兔每天都给小树浇水、捉虫、拔草。过了几个月以后，小树很快就长大了。到了秋天，小树长大了。''',
13:'''春天到了，阳光明媚，太阳公公从东方升起，小草渐渐发芽了。小乌鸦一家住在大树上。小乌鸦想找一个好朋友玩。
小乌鸦走出家门，它走到路上，看到远处有一座山，山下还有一片茂盛的森林。小乌鸦说：“真是太美了！”它继续向前方走去。小乌鸦看到树上有一只松鼠，它想：要不然我去找它玩吧。
小乌鸦飞到大树上，它说：“小松鼠，我们去玩吧。”小松鼠说：“好呀，好呀！”它们俩玩得很开心。这时，小松鼠看到小猴子正在用它的尾巴荡秋千呢！小松鼠说：“小猴子，我们去玩吧。”小猴子说：“好呀，好呀！”它们玩得很开心。小猴子看到天空上，一群大雁在飞来飞去。
它们玩着玩着，就玩累了。小乌鸦说：“我们明天再玩吧。”它们说：“好呀！”小乌鸦和小猴子告别，小松鼠跟小猴子告别，它们就一起回家了。''',
15:'''今天是我第一天上学。我进入教室，我不知道以后会怎么样。我和同学去上课，老师给我们讲了很多知识，我们也学到了很多的知识。同学们和我去上体育课，我们玩得很开心。
考试了，我考的分很高，最高的是数学，但是我没拿到奖状。我还是要祝贺那些拿到奖状的人，我真的很快乐。''',
16:'''一天，天气非常晴朗，蓝蓝的天空中飘着几朵白云，太阳像一个大火球一样照到了地上。
小兔想：找点种子种桃树，等桃子熟了就可以吃了。于是小兔就开始找种子，过了一会儿，小兔就找到了很多的种子。小兔天天给桃树浇水。过了一个月，小兔来看桃树，看见桃树已经长大了，小兔就把桃子一个一个地摘了下来，她的小篮子都装不下了。
小兔把桃子摘回来之后，就找小猴、小猪还有小猫来吃桃子。它们吃着吃着，小兔想：找伙伴吃桃子真是好。小兔心里很高兴。''',
18:'''一天早晨，小白兔高高兴兴地从屋里出来，手上拿着一个又圆又大的桃子。小白兔想：我吃完了桃子，就把桃核埋在地里，等着到了秋天成熟了再吃。小白兔的口水都流出来了，它就开始吃桃子。
小白兔吃完了桃子，再把地挖开，就把桃核扔到土里。过了几天，小白兔到外面去看自己种的桃树。它一看，桃树发芽了，小白兔可高兴了，就回家拿水壶、肥料、铲子，去给桃树浇水。浇完了桃树，再给桃树施肥、捉虫。小白兔慢慢地长大了。
到了秋天，桃树长大了，桃子也成熟了。小白兔就回家拿一个小篮子，就出去摘桃子了。小白兔摘了许多桃子，就说：“我还是请小猴、小猫、小猪，因为它们三个都是我最好的朋友。”说完，小白兔就回家了。
小白兔就给它们打电话。小白兔打完了电话，就开始准备桃子了。小猪和小猴、小猫到齐了，它们就开始吃桃子了。今天可真高兴啊！''',
19:'''星期天，阳光明媚，风和日丽，瓦蓝瓦蓝的天空上飘着朵朵白云。小老鼠家里没有食物，就要去找食物。忽然，小老鼠看见有一条大河，大河很深。小老鼠有点害怕，就抓住了柳枝。
一会儿，小老鼠看见有一个大西瓜，是切开的。小老鼠拿起铲子就开始挖。小老鼠挖完了，就在地上找了一根树枝，坐在“船”上，划着划着，小老鼠看见一个山洞。
小老鼠进到山洞里，把食物都找到了，放在了“船”上，就高高兴兴地回家了。鼠妈妈看见了，说：“你真是一个爱动脑筋的好孩子。”这个故事告诉我们要向小老鼠学习，学习它爱动脑筋的好品质。''',
21:'''有一天，天气晴朗、阳光明媚、万里无云、和风习习、百花盛开、百鸟争鸣。小老鼠想要过河，但是小老鼠没办法过河。小老鼠想了想，想出了一个好办法。
小老鼠看见一条柳树枝，小老鼠看见它后面有一条柳树的树枝：一荡，就像荡秋千一样，不就过去了么？小老鼠抓住柳树的树枝，往后一退，把脚抬起来一荡，没荡过去。小老鼠还没抓住，掉到了地上。
那时候，它没注意到后面有一大西瓜。小老鼠往后一看，后面有一块大西瓜。小老鼠用铲子把能吃的东西挖掉，当船。小老鼠把铲子扔掉，拿起一根木棍，划走了。
从故事中我们认识到，无论有什么方法，都要试一试，不要在那儿看。''',
23:'''小鸡过不去，让小鸭驮着它走，它们过了河。小鸭掉进坑里，小鸡说：“小鸭，你别怕，我来救你了。”小鸡想出了好办法，小鸡回家拿水桶，提水往洞里倒。洞里倒满水，小鸭得救了。小鸭和小鸡回家了。''',
24:'''在一个大森林里，住着可爱又聪明的小白兔妹妹和她的小伙伴们。有一天，天气特别晴朗，天空万里无云，小草绿油油的，就像给大地铺上了绿油油的地毯。小花散发着迷人的花香，吸引来了无数的蝴蝶、蜜蜂，在小花上面翩翩起舞。这时，一只小蜻蜓飞来了，也在上面跟着蝴蝶和蜜蜂在小花上面翩翩起舞。
春天到了，小白兔妹妹到了卖种子的商店。小白兔妹妹买了一些桃子的种子，小白兔妹妹到了一片绿油油的草地。小白兔妹妹拿出刚刚在商店里买的桃子种子，小白兔妹妹用铁锹挖了一个坑，小白兔妹妹把桃子种子轻轻地移到坑里面，又用铁锹把坑填好。小白兔又浇了浇水，小白兔妹妹天天细心地照顾桃树。
秋天到了，小白兔妹妹种的桃树种子长大了，小白兔妹妹高兴极了。小白兔妹妹跑回家，赶紧把筐拿出来，摘了桃子回家。小白兔把桃子给妈妈吃。小白兔妈妈抚摸着小白兔妹妹的头，说：“小白兔，你真是一个聪明又活泼的好孩子。”小白兔妹妹高兴地说：“妈妈，妈妈，这都是我们应该做的。”小白兔妹妹把摘下的桃子送给了小伙伴们吃，小伙伴们也夸小白兔是一个好孩子。''',
26:'''夏天来了，小花都开放了，小花的颜色五颜六色，大树上的叶子都变绿了，草地上的小草也都变绿了。
在一片森林里，住着许多可爱的小动物，小动物们也有“六一儿童节”哦。今天是小动物们的六一儿童节，来的小动物有小奶牛明明、小猴子皮皮、长颈鹿小姐、小刺猬东东、小兔子玲玲、小斑马白白，还有小老虎华华，它们都出来玩了。
小猴子皮皮说：“朋友们，我讲一下游戏规则……”皮皮说：“咱们玩跑步比赛吧，由小兔子玲玲来当裁判吧。”皮皮说完，小动物们就已经准备好了。小动物们准备好了的时候，玲玲就说：“预备，跑！”它们听到了小兔子玲玲的口号，就开始跑步了。先跑到终点的是小猴子皮皮。玲玲说：“跑步比赛的冠军是小猴子皮皮。”
跑步比赛玩完了，它们应该换个游戏玩了。小兔子玲玲说：“咱们跑步的游戏玩完了，咱们再玩捉迷藏吧。”它们说：“好啊，好啊！”玲玲说完，捉迷藏游戏就开始了。小兔子玲玲宣布：“小猴子皮皮来找我们！”它们的游戏都玩完了，小动物们就在草地上又吃又乐，可开心了。''',
27:'''清晨，天气晴朗，阳光明媚，太阳公公从东方升起来了。小花非常、非常好看，有红的，有白的，有蓝的，有紫的，有粉的，有黄的，有绿的，各种颜色都很好看。
小松鼠棉棉在家里玩着。小松鼠棉棉想：我可以找两个好朋友一起玩呀。小松鼠棉棉跟妈妈说：“妈妈，我想找两个好朋友玩。”妈妈说：“好吧。”小松鼠棉棉就去找朋友玩了。
小松鼠棉棉来到了一条小河边，荷叶圆圆的，非常好看，美丽极了！小松鼠棉棉看见荷叶上有一只小青蛙明明，在一片荷叶上唱着它的诗，小青蛙明明开心极了。小松鼠棉棉走到小青蛙明明面前说：“小青蛙明明，你愿意跟我做朋友吗？”小青蛙明明说：“我很愿意和你做朋友。”
小松鼠棉棉又看见了小乌鸦琳琳，在天空中飞来飞去。它飞到大树上的树枝上。小松鼠棉棉说：“小乌鸦琳琳，你愿意和我做朋友吗？”小乌鸦琳琳说：“我很愿意。”小青蛙明明也说：“小乌鸦琳琳，你愿意跟我做朋友吗？”小乌鸦琳琳说：“我愿意。”
它们一起跳舞，一起唱歌，一起玩耍，一起荡秋千。它们玩得很开心。到吃饭的时候了，小青蛙明明和小松鼠棉棉还有小乌鸦琳琳，一起开开心心、高高兴兴地回家了。''',
28:'''在一个鸟语花香的早晨，小草绿油油的，小花很美，小鸟在大树上唱歌。蚂蚁在家里吃完饭，出来散步。它走着走着，看见机器人。它说：“机器人，你在干什么？”机器人说：“我在看大象。”
小蚂蚁看见大象在那里干活，就跑到大象身上骑着大象。机器人看见了，很高兴，它回到家准备好了野餐的食物和帐篷。它背着东西出发了，小蚂蚁也出发了。它俩来到森林的大草坪上开始野餐。
它们吃完东西，躺了下来睡觉。等它们睡醒时，忽然看见一只老虎，它们才知道这是老虎的家。它们看见老虎正在睡觉，就偷偷地走了。它们走着走着，看见它们来的大草坪上，食物已经被大老虎给吃掉了。它们把行李整理好之后就回家了。
大老虎醒来后，看见机器人和蚂蚁不见了，很生气。它想：明天它俩要是再来，我就直接把它们给吃掉。它又想：明天它们肯定还会来，我只要等它们睡着，把它们给吃掉就好了，这样我就能填饱我的肚子了。
之后，它就去找别的老虎，说明天吃掉机器人和蚂蚁。那些老虎说：“我们知道了。”这回，这件事被机器人听说了。它们明天再也没有出去，在家里玩，它们很高兴。从此，它们再也没有出去，就在家里玩耍，不再出去玩了，再也没有出去玩过，再也没有出去玩过。''',
29:'''动物王国里住着一群可爱的小动物，比如说，可爱的蚕宝宝、大耳朵的大象，还有很多这样的小动物，它们身上有趣的器官都有用处。
一天早晨，小动物们听到外面传来了嘎吱嘎吱的响声。小动物们一看，原来森林里来了一个小机器人。小动物们看见了，都跑了出来，它们和小机器人做了好朋友。每天，大家和机器人都友好地相处，很快乐。
炎热的夏天来了，小动物们都在家里乘凉。忽然，小动物们听见大树倒塌的声音，很奇怪。它们伸出头来，一看，原来有一个很大的机器人走了过来。小机器人看见了，踢了一脚大机器人。大机器人用脚一踢，把小机器人踢飞了。
这时，大象来了。大象用它的大尾巴把机器人打倒了，可是大机器人又站了起来，再攻击大象。大象用它那粗壮的手，把大机器人再次打倒在地。大机器人生气了，一使劲，也把大象踢了出去。大象重重地摔在了地上。
这时，蚕宝宝出来了。它爬到大机器人身上，乱蹦乱跳。大机器人躺在了地上，说：“痒死了，痒死了。”可是，蚕宝宝依然没有停下来。蚕宝宝钻进了机器人的肚子里，在大机器人的身体里乱蹦乱跳，把大机器人疼得“嗷嗷”直叫。最后，机器人还是活活地死了。
大家都说蚕宝宝最棒，蚕妈妈也为蚕宝宝骄傲。你看，不要小看比你小的人。''',
30:'''一天早晨，天气十分晴朗，瓦蓝瓦蓝的天空飘着朵朵白云。火辣辣的太阳照到大地上，暖烘烘的，舒服极了。碧绿碧绿的小草给大地铺上了一层厚厚的绿毯子，五颜六色的鲜花引来了无数的蜜蜂和蝴蝶。
小猴子在街上散步。小猴子走呀走，看到一棵桃树，小猴子高兴极了。小猴子跑到桃树前，摘了一个桃子，就大口大口地吃了起来。不一会儿，小猴子吃饱了，就把桃子里的核扔在了地上。
可爱的小兔子从家里出来了。小白兔走呀走，看到地上有一个桃核，就捡起来了。小白兔想：要是把这个桃核种成一棵桃树，那该多好呀！小白兔说干就干。小白兔挖好树坑，把桃核扔下去，然后再填土。小白兔天天给桃树浇水、施肥、拔草、捉虫。
小桃树很快就长大了。过了一个星期，小桃树变成了很高很高的大桃树，树上还结满了许多桃子。小白兔挎着蓝筐去摘桃子。小白兔摘呀摘，终于摘完了。小白兔把这些桃子拿回家里，给大家吃。小白兔唱着歌跳着舞，回家了。小白兔到了家里，就给小猴和小猫还有小猪分桃子，分完了就开始吃了起来。小白兔想：这一天可真开心呀！''',
}
NOTES={
11:('faithful_candidate','抛坑/选里/给天等可据上下文修；小白兔种养、几月到秋长大和原末完整子句均保留。末逗号改句号是已有完整结局的标点，不补桃子丰收。',['开始抛坑','小白兔给天都给小树','到了秋天，小树长大了，']),
12:('isolate_uncertain_corruption','多处不能唯一还原，含空对白。不能靠熟悉捉迷藏模板猜补词、动作和台词。',['尅大笔铺上打动弹','他们在乎、万藏猫猫','不感到楼身份','小天使又高兴的说：“”']),
13:('faithful_candidate','主要修对白边界、它们俩、用尾巴荡秋千及字数尾。大雁仅被看到不自动变新玩伴；原告别与一起回家保留，不新增邀雁情节。',['正在有它的尾巴倒秋千','小乌鸦说：“真是太美了','字数328']),
14:('isolate_identity_and_role_uncertainty','现实同学姓名残留且一处名字/说话动词边界不明，不能猜改真人姓名再声称角色忠实。只留本地待澄清/再脱敏，不送GPU。',['刘洋说，当老鹰不管刘洋说想什么办法','范明瑞也会迎']),
15:('faithful_candidate','只改怎么样、考的分、人/得、标点，保第一天到考试的儿童叙述压缩和没获奖仍祝贺原结局；不补学期或新奖。',['第一天上学','考试了我打的分很高','没拿到奖状']),
16:('faithful_candidate','照到/过一会儿/摘下来等词法修，保过一个月长大收桃的动物童话时间，不改几年也不伪作农艺事实。',['太阳像一个大火球一样找到了地上','过了一个月','摘下了来']),
17:('isolate_uncertain_corruption','已知萝卜叶线索不能确定戒子是何菜、萝卜拍是何菜及破损母亲台词。不能用常见拔萝卜故事填未知。',['看见了戒子和青菜','妈妈给她跑了萝卜汤还有萝卜拍','孩子你可真帮妈妈为你叫奥']),
18:('faithful_candidate','给小白兔浇水由后句浇完桃树可唯一纠为给桃树；原小白兔慢慢长大可为角色随季节成长，保留，不擅换主语成树。修引号、因为和电话重复，保原季节与三个朋友。',['就去给小白兔浇水了，浇完了桃树','小白兔慢慢的长大了','小白兔就打电话给他们打电话']),
19:('faithful_candidate','修很深/一根树枝/高高兴兴地/总结句主语。挖西瓜作船、洞里找食物是动物寓言，不按现实工程、安全操作或食物闭世界审计重写。',['大河还深','找了一个树枝','通过这个故事告诉我们']),
20:('isolate_uncertain_corruption','人物我/他混杂同时白县、再传、西瓜的血等多个关键动作用词无法唯一确定，不能猜船造法与取食动作。',['看见办理阿西瓜又大又红','我想再传','拿白县','挖西瓜的血']),
21:('faithful_candidate','荡/挖掉/在那儿等同音修和标点，保第一次没过落地、后挖瓜乘船原结果；不改试了几种办法的价值判断成新安全训诫。',['一档','没当过去','挖调','不要在哪儿看']),
22:('isolate_truncated','末尾直接截在不完整人物称呼，缺学习动作与结果，不能补小鸭学会游泳。',['说完，小粉和小']),
23:('faithful_candidate_privacy_footer_removed','只纠重复来、提水句、说话边界，完整保小鸡小鸭互助。显式作者/班级尾注移出正文到本地追溯，不删故事；源参考题可能含开场，不把题目补进正文。',['提水还拿往洞里倒水','小鸭得救了','张弛一年一']),
24:('faithful_candidate','妹妹性别代词、铺地毯、筐与摘桃宾语和标点可确定；保春播秋收童话、妈妈夸和分给伙伴。原对白我们不强改我，不把谦称集体词按闭世界判多出参与者。',['妹妹和他的小伙伴们','扑上了绿油油的地毯','把框拿出来，摘回了家']),
25:('isolate_uncertain_single_span','游戏主线可懂，但草丛中眨着两个苹果可能为扎着/比喻眼睛等，不能唯一确定；原找一再四再一未宣全找到，不按名单算术改原数字。待原词澄清，不用新景重写这段。',['还眨着两个又大又红的两个苹果','又找到了四个小动物']),
26:('faithful_candidate','去重复虚词、长颈鹿/由/再玩/开始等，捉迷藏找者仍小猴皮皮，原冠军与野餐结尾保留。主语混杂末句只理顺原已给玩完，不补比赛名次或新剧情。',['长劲鹿小姐','由于小兔子玲玲来当裁判','小兔子玲玲宣布找的小动物们小猴子皮皮','我们把，它们的游戏都玩完了']),
27:('faithful_candidate_title_mismatch','正文是松鼠/青蛙/乌鸦，保原角色不据旧题猴子换鸟。修荷叶、开心、对白、字数尾；诗仍诗不擅换歌。后续自然query须另审，不把原题当gold。',['小乌鸦琳琳','唱着他的诗','很看心']),
28:('faithful_candidate_suitability_pending','准备野餐/已经被/整理/那些等上下文同音错可修；保反派计划、机器人听说和永久不再外出原结局及重复，不美化励志。虎可在角色睡时取食再睡，不能仅见睡/吃字就闭世界判时间矛盾。语义/价值适用须root独审。',['尊卑好了也岑的食物','你写老虎说我们知道了','从此他们再也没有出去']),
29:('faithful_candidate_age_content_pending','修伸/友好地/打倒/摔/疼得与引号，保大尾巴和粗壮的手等童话拟人；不改大象鼻子或编真实生物学。原战斗与机器人死亡结局完整保留；小学金标适龄/价值需另审，不能因有校对稿自称通过。',['大象用他的大尾巴','大象用它那粗壮的手','最后，机器人还是活活的死了']),
30:('faithful_candidate','核/然后/结满/开始等校对，保一星期长成桃树的明确童话压缩与原分桃结局。蓝筐可为颜色，保蓝不擅判漏草头；重复回家可为先总后分，不截后半改新结尾。',['过了一个星期','还接满了许多桃子','挎着蓝筐','448个字']),
}
LEDGERS=[BASE/'legacy-body-pilot-v1/independent-source-review-v1/reviews.local-only.jsonl',BASE/'legacy-editor-retry-v2/independent-review-v1/reviews.jsonl',BASE/'legacy-body-pilot-v1/root-reviewed-body4-v1/body-review.integrated.jsonl',BASE/'bnu8119-sample30-initial-review-v1/opened30-source-ledger.local-only.jsonl']
assert sha(JOBS.read_bytes())==EXPECTED
jobs=list(map(json.loads,JOBS.read_text(encoding='utf-8').splitlines()))
sources=list(map(json.loads,SOURCES.read_text(encoding='utf-8').splitlines()))
source_map={s['legacy_id']:(i+1,s) for i,s in enumerate(sources)}
ledger_rows=[(p,sha(p.read_bytes()),list(map(json.loads,p.read_text(encoding='utf-8').splitlines()))) for p in LEDGERS]
reviews=[];candidates=[];isolated=[]
for line in range(11,31):
 job=jobs[line-1];m=job['metadata'];body=job['prompt'].split('原文：\n',1)[1]
 assert sha(body.encode())==m['teacher_body_sha256']
 source_line,s=source_map[m['legacy_id']];assert body==s['teacher_body'] and sha(s['original_legacy_body'].encode())==s['original_legacy_body_sha256']
 assert s['source_grade']==m['source_grade']
 hits=[]
 for p,h,rr in ledger_rows:
  for idx,r in enumerate(rr,1):
   why=[]
   for k in ['source_body_sha256','body_sha256','raw_body_sha256']:
    if isinstance(r.get(k),str) and r[k] in {s['teacher_body_sha256'],s['original_legacy_body_sha256']}:why.append(k)
   if r.get('document_id')==s['document_id'] or r.get('original_work_id')==s['legacy_id']:why.append('id')
   if isinstance(r.get('raw_index_zero_based'),int) and r['raw_index_zero_based']==s['bnu_raw_index']:why.append('bnu_raw_index')
   if why:hits.append({'ledger':str(p.relative_to(ROOT)),'ledger_sha256':h,'line':idx,'row_sha256':objsha(r),'matched_by':why})
 decision,reason,quotes=NOTES[line];assert all(q in body for q in quotes)
 privacy=[]
 if line==14:privacy=[{'kind':'possible_real_classmate_names_and_ambiguous_name_boundary','scope':'body','action':'held_local_no_renaming_guesses'}]
 if line==23:privacy=[{'kind':'explicit_author_class_footer','scope':'body_tail','action':'removed_from_candidate_body_only; original retained local'}]
 r={'upload_source_line_one_based':line,'legacy_id':m['legacy_id'],'parent_document_id':m['original_work_id'],'source_grade':m['source_grade'],'source_grade_unchanged':True,'source_title_local_only':m['title'],'source_title_not_gold_query':True,'reviewer_editor':'legacy_review AI; faithful local editor, not independent approver or human expert','reviewed_at':datetime.now().astimezone().isoformat(),'input_file':str(JOBS.relative_to(ROOT)),'input_file_sha256':EXPECTED,'input_job_sha256':objsha(job),'body_extracted_after_literal_marker':'原文：\n','extracted_body_sha256':sha(body.encode()),'source_job_body_hash_matches':True,'source_identity_local_pointer':{'file':str(SOURCES.relative_to(ROOT)),'file_sha256':sha(SOURCES.read_bytes()),'line':source_line,'row_sha256':objsha(s),'document_id':s['document_id'],'bnu_raw_index_zero_based':s['bnu_raw_index'],'bnu_raw_row_sha256':s['bnu_raw_row_sha256'],'original_legacy_body_sha256':s['original_legacy_body_sha256']},'source_attribution':m['source_attribution'],'license':m['source_license'],'license_basis':'frozen supplied source metadata, not new legal verification','original_body':body,'decision':decision,'reason':reason,'literal_evidence':[{'quote':q,'start':body.index(q),'end':body.index(q)+len(q)} for q in quotes],'prior_review_identity':{'limited_ledgers_checked':[{'path':str(p.relative_to(ROOT)),'sha256':h} for p,h,_ in ledger_rows],'matches':hits,'no_prior_semantic_review_found_in_these_ledgers_only':not hits,'not_exhaustive_history_search':True,'preexisting_legacy1939_parent':True,'opened_current_development':True,'blind_holdout':False},'privacy_findings':privacy,'privacy_independent_recheck_required':True,'not_for_gpu_or_external_upload':True,'local_only':True,'expert_fact_review_claimed':False,'training_ready':False,'deployment':False,'new_parent_count':0}
 reviews.append(r)
 if line not in EDITED:isolated.append(r);continue
 new=EDITED[line]
 assert not any(t in new for t in ['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']) and '\r' not in new
 operations=[];working=body;shift=0
 for tag,i1,i2,j1,j2 in difflib.SequenceMatcher(a=body,b=new,autojunk=False).get_opcodes():
  if tag=='equal':continue
  old=body[i1:i2];replacement=new[j1:j2];pos=i1+shift
  assert working[pos:pos+len(old)]==old
  before=sha(working.encode());working=working[:pos]+replacement+working[pos+len(old):];after=sha(working.encode())
  operations.append({'kind':tag,'original_start':i1,'original_end':i2,'candidate_start':j1,'candidate_end':j2,'apply_current_offset':pos,'before':old,'after':replacement,'before_body_sha256':before,'after_body_sha256':after,'reason':'faithful local spelling/grammar/punctuation/referent correction; explicit footer handling separately recorded; no event or ending replacement'})
  shift+=len(replacement)-len(old)
 assert working==new
 candidates.append({'upload_source_line_one_based':line,'legacy_id':m['legacy_id'],'parent_document_id':m['original_work_id'],'source_grade':m['source_grade'],'source_title_local_only':m['title'],'input_file_sha256':EXPECTED,'source_job_sha256':objsha(job),'source_identity_local_pointer':r['source_identity_local_pointer'],'original_body_sha256':sha(body.encode()),'body_raw_sha256':sha(new.encode()),'original_body':body,'body_raw':new,'operations':operations,'full_unified_diff':''.join(difflib.unified_diff(body.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='deidentified-legacy-source',tofile='faithful-local-editorial-candidate')),'original_characters':len(body),'candidate_characters':len(new),'length_change_is_proofreading_not_new_grade':True,'event_roles_numbers_ending_preservation_note':reason,'source_attribution':m['source_attribution'],'license':m['source_license'],'author_original_attribution_local_pointer':r['source_identity_local_pointer'],'source_title_query_mismatch_review_required':line in (23,27),'privacy_findings':privacy,'author_footer_removed_not_story_cut':line==23,'age_content_review_pending':line in (28,29),'editor':'legacy_review AI','editor_is_not_independent_approver':True,'independent_review_pass':False,'local_only':True,'not_for_gpu_or_external_upload':True,'privacy_independent_recheck_required':True,'training_ready':False,'deployment':False,'new_parent_count':0})

def write(name,rows):
 p=OUT/name
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for r in rows:f.write(canon(r)+'\n')
 return {'rows':len(rows),'sha256':sha(p.read_bytes())}
files={n:write(n,rr) for n,rr in [('first20.reviews.local-only.jsonl',reviews),('first20.candidates.local-only.jsonl',candidates),('first20.isolated.local-only.jsonl',isolated)]}
manifest={'input_sha256':EXPECTED,'reviewed_source_lines':[11,30],'reviewed_original_parents':20,'faithful_local_candidates':len(candidates),'isolated':len(isolated),'isolated_lines':[r['upload_source_line_one_based'] for r in isolated],'all_extracted_body_sha_matches':True,'privacy_residual_lines':[14,23],'known_prior_review_hits_in_limited_ledgers':sum(bool(r['prior_review_identity']['matches']) for r in reviews),'not_blind_not_new_works':True,'local_only':True,'nothing_uploaded_to_gpu_or_external_api':True,'files':files,'training_ready':False,'deployment':False,'new_parent_count':0}
with (OUT/'first20.manifest.local-only.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(manifest,ensure_ascii=False))
