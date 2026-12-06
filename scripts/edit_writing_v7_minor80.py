"""Bounded, individually authored edits; never an independent quality approval.

Frozen teacher text and actual source reviews stay immutable. Every replacement
has exact normalized and raw spans, intermediate hashes and a complete diff.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import difflib
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'out/balanced-course-training-20261203'
SOURCE = BASE / 'writing-v7-200-parsed-v1/bodies.candidate.jsonl'
REVIEWS = BASE / 'writing-v7-200-review-inputs-v1/combined-full200-review-v1/reviews.jsonl'
SOURCE_SHA = '59939e44b60066158391323f6ed42deae7c758e3e9287765f29dfbeda00b4aad'
REVIEWS_SHA = 'eb46ed24031511f0c8f4f6ed78bfdaddb1f83bebb6e05d239ac9de5f0a90e459'
POLICY = ROOT / 'data/balanced-writing-v1/scope-v2/contract.json'
POLICY_SHA = '9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd'
JOBS = ROOT / 'data/balanced-writing-v1/body-batch-v7/frozen-plain-t0-v2-reading/jobs.body.jsonl'
JOBS_SHA = 'f28fc93f5b566a6a7307a7b7d0d5dbd5f35c41e28cb79f60f7ae05bda00dd66b'
OUT = ROOT / 'data/balanced-writing-v1/body-batch-v7/minor80-editor-v1'
TASK_LABELS = tuple('【' + x + '】' for x in ('对话','作文','解题','推理','工具','推导'))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def single(text):
    return re.sub(r'\s+', '', text)


# Each tuple is (exact old text, authored replacement, evidence/purpose).
# No generated search/replace rules infer semantic correctness.
EDITS = {
1:[('我要把这消息告诉舅舅。','我要把这消息告诉你舅舅。','叙述者称舅舅，外婆对孩子说明亲属关系'),
   ('按住“+”键','按住录音按钮','不把加号当作录音按钮；只用通用控件称呼'),
   ('舅舅，你猜猜看','儿子，你猜猜看','外婆对自己的儿子发语音'),
   ('看着手机屏幕上的回放','听着手机里的语音回放','语音回听动作'),
   ('外婆看着回放','外婆听着回放','语音回听动作'),
   ('舅舅，院子里的第一朵花开啦！','儿子，院子里的第一朵花开啦！','后续同一收信人的称谓保持一致')],
2:[('厨房里弥漫着妈妈忙碌的身影','厨房里弥漫着饭菜的香味，妈妈正在灶台前忙碌','修正弥漫与身影搭配'),
   ('我赶紧端上一碗热腾腾的面条','妈妈重新煮好面，我赶紧端上一碗热腾腾的面条','原卡明确爸爸到家后重新煮面'),
   ('准备离开','准备回房休息','晚归后在家休息的收束'),('转身离去','转身回房','后续动作一致'),
   ('爸爸远去的背影','爸爸慢慢走回房间的背影','不再暗示晚归后又离家')],
3:[('我轻轻关上了相册，心中充满了温暖和感激。','','前文已合上相册，删除重复结尾动作')],
6:[('虽然葱没有一夜之间长成大树','虽然葱苗还小','去掉混入正文的否定示例，保持数日观察')],
7:[('你们俩真是贴心的孩子。','你们俩真贴心。','母亲不把丈夫也称为孩子')],
9:[('我们一起完成了那首歌，虽然中间有些小插曲，但最终还是顺利地结束了。','我们又跟上了节拍，继续唱着那首歌。','歌曲只在来电后唱到结尾'),
   ('而是继续唱起了那首歌','而是接着唱那首歌','继续同一首尚未结束的歌')],
15:[('我犹豫了一下，但还是决定买下它。','我把这一本放回原处，继续挑选，终于找到一本价格在预算内的素描本，就买了下来。','原卡要求能负担的一本，不编额外钱款来源')],
19:[('“这就是小红，”妈妈指着照片说，“她现在在哪里呢？”','“这就是小红。”妈妈指着照片说。我好奇地问：“她现在在哪里呢？”','问句归属明确；不编旧友现居地')],
21:[('小妹妹，我是你的大姐姐，你该叫我小姨。','你把我当成姐姐啦，其实该叫我姑姑。','题名侄女与女性叙述者对应姑姑，不编具体真实家庭资料'),
    ('小姨','姑姑','后续称呼统一；实际仅虚构作文角色')],
22:[('我们查了一下字典，确认“明”字的解释，果然就是“日月照耀，两面通明”。','我们翻字典，看到“明”有明亮的意思，再结合“日”和“月”组成的字形，觉得这个谜底合适。','删除虚构逐字词典释义，保留查字与猜谜过程')],
24:[('弟弟指着最后一块边角，问我：“这一块放哪里呢？”','弟弟指着最后空着的一处边角，问我：“这一块在哪里呢？”','指向缺口而不是尚未找到的实体拼图片')],
25:[('一个透明的纸杯','一个小纸杯','原卡普通纸杯，不编透明材质')],
26:[('等它们完全成熟，你就可以尝尝了。','这些今天先不摘，我们把干的、嫩的样子画下来。','原卡只观察绘画，不把未知豆种成熟当作直接采食许可'),
    ('虽然没有直接品尝到新鲜的豆荚，但我对它们有了更深的理解。','虽然只是观察，我却对豆荚不同阶段的样子有了更深的印象。','后续只观察的收获保持一致')],
30:[('一道浅浅的划痕','一道淡淡的蜡笔印','原卡作画留下旧印，明确媒介以消除动作含混'),
    ('用手指在桌上画画','用蜡笔在桌上画画','与印记媒介一致，不作为用户真实童年事实')],
31:[('今天，我要攻克一个新和弦——C大调和弦。','今天，我要练习一个总让我停顿的新和弦。','不把缺弦指位当已核对的具体教程'),
    ('老师告诉我，要单独练习两个关键手指的位置，于是我决定回家后好好练一练。','老师之前告诉我，要单独慢练两个关键手指的位置，现在我就照着练起来。','人已在家，明示老师的建议来自此前'),
    ('我把那段难过的和弦分解开来，先练习左手的无名指放在第二品上，再练习中指放在第三品上。','我把那段难换的和弦动作分解开来，先让一个手指找准位置，再慢慢加上另一个手指。','只保留原卡两指慢练经验，删除未核验弦品细节'),
    ('终于，我可以流畅地完成整个和弦转换，不再有任何停顿。','终于，我可以慢速连上这段和弦转换，停顿也少了。','原卡仅慢速连上，不夸成一夜高速熟练')],
33:[('第一首曲子结束后','第二首曲子演奏完后','回忆第二首中段必须在第二首已经演奏之后')],
36:[('一本同学推荐的书——《星际迷航》','一本同学推荐的原创科幻故事读本','将合成情节显式框定为无真实书名的原创材料；不伪引现有作品')],
37:[('我深吸一口气，尝试着松开手，但刚一松手，车子就摇晃起来。我赶紧抓住把手，心里更加紧张了。','我深吸一口气，握稳车把慢慢踩踏板。爸爸试着松开扶车的手，车子一晃，他又赶紧扶稳，我心里更加紧张了。','松开的是爸爸扶车的手，初学者一直握车把'),
    ('我试着松开手，但心里还是有些不安。','爸爸试着逐渐松开扶车的手，我始终握稳车把，心里还是有些不安。','后续同一动作主体保持一致')],
38:[('几个小时后，老师打开窑炉，拿出我的小碗。我接过它，轻轻抚摸着表面，虽然还带着一些温度，但已经不再是生硬的陶泥了。','烧制结束并充分冷却后，老师确认可以取出，才把小碗拿给我。我接过它，轻轻摸了摸已经冷却的表面，它已经烧成了一只坚实的小碗。','明确冷却与成人确认，不臆断任何窑型烧制小时数')],
40:[('回家的路上，我反复练习那几小节','回家后，我坐到琴前反复练习那几小节','练琴动作在有琴的地方发生')],
41:[('读完《一个故事》','读完一本原创故事读本','明确合成读书情境的原创材料边界；不虚构真实书籍归属'),
    ('这时，同桌小明问我','第二天，我把稿子带到学校。同桌小明问我','编辑者全文回读发现夜晚家中直接接同桌对话，补清到校转接')],
42:[('慢慢地将空气从鼻孔中吐出，同时尽量保持头部在水中。','慢慢地将空气从鼻孔中吐出，先在岸上把动作练熟。','池边先练动作，后文才由教练扶着下水')],
43:[('绊倒了绳子','被绳子绊住','动作受事修正')],
58:[('看看这个蝴蝶结是不是勒紧了','看看这个蝴蝶结是不是系稳了，松紧是否合适','系牢与勒紧分开'),
    ('发现蝴蝶结确实很紧，不会松开','发现蝴蝶结系得稳，松紧也合适','不把越勒越紧当完成目标')],
59:[('小组给一段课文故事配音','小组给一段原创秋景故事配音','不给未核材料假托课文来源'),
    ('那天，我们选了一首小诗，叫做《秋日私语》，里面有一段描述了秋天的雨声和落叶的脚步声。','那天，我们选的原创片段里写了秋雨和一个人走过落叶时的脚步声。','去掉未核具名作品，将声音对应清楚可配的原创场景')],
63:[('以免弄脏报纸','以免散土落到报纸外的地面上','垫报纸本来就是接散土'),
    ('我们一起将积水倒进旁边的垃圾桶','我们一起把托盘端到水池边倒掉积水','不在清洁任务中把水倒进放垃圾的桶；原角色和排积水目的不变')],
64:[('太阳渐渐升高','午后的阳光照着被子','不为午后再升高臆造时区地点'),
    ('晒被子不仅能杀菌，还能让被子更加蓬松舒适','晒过的被子摸起来更干爽、蓬松','只保留家人可观察的经验，不作未经条件限定的消毒保证')],
68:[('我抬头望向天空，发现自己的手上有泥土','我低头看了看，发现自己的手上有泥土','视线和观察对象衔接'),
    ('我们摘完了所有的豆角','我们摘好了这次要采的成熟豆角','前文尚有嫩荚不能摘，不让所有量词抹掉保留状态')],
69:[('尽量不让刷子碰到鞋面造成损伤','避免用力过猛磨损鞋面','刷子接触鞋面而不是悬空清洁')],
71:[('我拿起老师发的浇水壶，轻轻地浇在干燥的土壤上。对于那些已经湿润的植物，我则只是轻轻晃动花盆，让多余的水分流走。这样既保证了植物得到足够的水分，又不会造成浪费。','我对照老师给的照料说明，给需要浇水的那几盆慢慢浇水。对于那些土壤还湿润、说明中不需要再浇的，我先不加水。每一盆都按说明分别处理，没有倒同样一杯水。','使用原卡老师分盆说明，不用未知植物通用养护规则'),
    ('托盘里还有一些多余的水','托盘外还有一些洒落的水','原卡擦托盘外的落水，与地板湿滑衔接')],
74:[('把它们一本本放进文件夹','把它们一份份放进文件夹','试卷量词，不擅认装订成册')],
76:[('满载而归的报纸捆','一捆捆整理好的报纸','去除不贴切的载物主语成语')],
85:[('有些衣服已经快干了，便把它们取下来','有些衣服已经干了，便把它们取下来','收叠必须是已干而非快干'),
    ('准备取下剩下的湿衣服','准备看看剩下的衣服是否晾干','避免尚湿时直接全部收叠')],
106:[('教我了一个简单的扭腰动作','教了我一个简单的扭腰动作','动词和宾语词序')],
109:[('我继续坚持着，一圈、两圈……','我继续按这样的节奏走跑交替，一步一步向前。','原卡目标一圈，去除先两圈后完成一圈的计数矛盾')],
120:[('担心自己会落后太多','担心自己保持不稳','慢骑不是比谁更快'),
     ('虽然速度很慢，但我心里却感到一种成就感','我慢慢骑着完成了这次平衡挑战，心里感到一种成就感','不把慢骑要求反写成不足')],
123:[('妈妈在一旁看着我们，微笑着走过来，帮我重新系好鞋带。','我先把左右两只鞋换回正确的位置，妈妈才微笑着走过来，帮我重新系好鞋带。','原卡发现穿反后先换好，系鞋带不能代替换鞋')],
125:[('我笑了笑，慢慢地把手伸进纸箱','小猫又钻回了纸箱，我笑了笑，慢慢地把手伸进纸箱','补清原猫从箱外回箱的动作，不瞬移'),
     ('我收拾好东西，准备离开。','我开始收拾散在旁边的小玩具。','保持居家场景，不臆添庭院站位'),
     ('我笑着对它说：“我们回家吧。”小猫似乎听懂了我的话，跟着我走进了屋内。','我笑着对它说：“该收拾啦。”小猫又在纸箱旁蹭了蹭，我把它常玩的球收好。','不在已经在家的情境再次回家')],
129:[('我重新回到自己的座位上，开始认真地复习今天的课程内容。','我留在座位上，开始认真地复习今天的课程内容。','自整理书包以来尚未离座')],
131:[('按照剧本，我应该说：“老师，您能不能慢一点讲？”但他却接了一句：“不行，你得快点跟上。”','按照剧本，我应该先说：“老师，您能不能慢一点讲？”可我还没开口，他就抢先接了一句：“不行，你得快点跟上。”','明确错误是抢先接棒，不凭空编剧本原句')],
132:[('我注意到他总是慢半拍，动作也不那么到位。','','爸爸此时仍坐着看电视，尚未被邀请一起做操')],
135:[('第一天，我看到豆子还是硬邦邦的，没有一点变化。','第一天，我没有看到豆子发芽。','原卡后来确认是熟豆，去掉不必要且未被原卡支持的硬度细节'),
     ('正当我准备放弃时，老师走进教室，手里拿着一些豆子。她告诉我们，这些豆子已经煮熟了，所以不会发芽。我有些失望，但还是决定继续观察剩下的生豆子。','我把那几颗一直没变化的豆子带到学校，请老师一起看。老师告诉我，这一组已经煮熟了，不会发芽。我有些失望，便把这次没发芽的结果记下来。按照老师的建议，我回家另取生豆，开始新一组观察。','原卡旧组熟豆不再期待发芽，新组生豆显式另取'),
     ('下午放学后，我再次检查那些生豆子。','新的观察开始后，我每天都会检查那些生豆子。','编辑后重读，避免回家取种后又突接放学，按新组连续观察叙述'),
     ('第二天早上，我一进家门就迫不及待地去看那些豆子。','第二天早上，我起床后就迫不及待地去看新一组生豆。','居家早晨视点与新旧组隔离')],
145:[('走廊里回声的效果真的很神奇，我试着叫了几个不同的名字，每个名字都带着回声，像是在和自己对话。我们还尝试着用不同的音量和语调来测试回声的变化，声音在走廊里跳跃，就像是在玩捉迷藏。','我回想着刚才那一声延后传回的“小兔”，感觉像是在和自己对话。我们没有再试，只把这次听到的变化记在心里。','原卡只轻声一次，不删口头约定后仍反复试')],
147:[('我小心翼翼地取出面团，发现它已经变成了金黄色，散发出诱人的香气。','大人戴好隔热手套取出烤盘。等饼干凉一些后，我走近观察，发现它已经变成了金黄色，散发出诱人的香气。','成人负责烤箱，孩子稍凉后观察'),
     ('看着我手中的饼干','看着烤盘里的饼干','此前只是观察，未凭空已拿起')],
148:[('午休铃声响了，同学们纷纷放下手中的玩具，准备开始猜动作游戏。','午休前，同学们放下手中的玩具，准备玩猜动作游戏。','原卡是午休前玩游戏，按实际原卡修正开场时段'),
     ('游戏结束时，大家虽然没有得到老师的表扬，但都感到很开心。他们互相分享着彼此的动作，脸上洋溢着满足的笑容。午休时间在欢声笑语中悄悄溜走，大家带着愉快的心情回到了各自的座位上。','游戏结束后，大家安静地坐好，让晓晓继续休息。直到午休结束铃响，晓晓醒来，我们才小声交流刚才的动作，脸上都带着笑意。','结束午休后才能恢复交流，保留体贴同伴的约定')],
149:[('“哈哈，这下你是不是觉得自己长了胡子？”同桌小明看着我的自画像','到学校后，我把画拿给同桌看。“哈哈，这下你是不是觉得自己长了胡子？”小明看着我的自画像','补清家中起床画画到校内同桌看画的转接')],
153:[('一个故事讲的是小猫和小狗在森林里玩耍。','我们读的一段原创故事写的是小猫和小狗在森林里玩耍。','材料边界明确原创'),
     ('我说道，“小猫心里想着','我说道：“前面这些是原文已有的情节，接下来的心理和帮助小鸟的经过，是我自己创编的。”接着，我继续讲：“小猫心里想着','在真正新增心理和小鸟前显式标明改编边界')],
157:[('原来企鹅是为了适应寒冷的海洋环境才进化成了这样。','原来，企鹅虽然不会飞，却有适合游泳的身体结构。','编辑者全文回读去除寒冷作为唯一演化原因的过度概括，只保留已给的游泳结构说明'),
     ('不过，书上还有一句话我不太明白：“北极熊的脚掌很宽大，是为了在冰面上行走时减少滑倒。”','不过，我还有一个问题不太明白：“北极熊的脚掌有什么特点？”','删除未核验错误的单因素解释，把新问题留下'),
     ('还是不明白这句话的意思','想再弄清它们的作用','新文本已是自己的提问，不再指向被删除的原错误解释句'),
     ('妈妈见我还在思考，便说：“北极熊的脚掌宽大是为了在冰面上行走时增加摩擦力，这样就不容易滑倒了。”我点了点头，明白了这个道理。','妈妈见我还在思考，便说：“这个问题我们还要一起查资料，先把问号留下来。”我点了点头，把这个问题记在纸上。','不替老师捏造新科学事实；原卡允许保留待学问题'),
     ('决定等长大后再去了解更多关于动物的知识','决定下次继续查资料，了解更多关于动物的知识','待学问题不是已经解决或无限推迟')],
158:[('我把两张纸夹在书页之间','我把这张新纸夹在妈妈写字的那一页旁','妈妈原字在书页上，没有凭空第二张散纸')],
160:[('我读得更加投入，直到夜深才依依不舍地合上书页。','我读得更加投入，但到了自己安排的时间，还是记下停读的位置，依依不舍地合上书页，准备下次继续。','执行分次阅读计划，不以熬夜证明效果')],
161:[('即使读的是大人写的书','即使读的是你原先以为只适合大人读的书','作者是成人不等于书只面向成人')],
170:[('读完《一个故事》','读完一段原创故事','不伪托真实书名'),
     ('这棵橡树来自故事，木桥也是，但这条小路是我自己想象出来的。','这棵橡树、木桥和小路都来自故事，小路上的落叶和颜色是我自己想象后添上的。','区分原文已有小路和新增落叶色彩')],
171:[('小组发言时，轮到我们组发言。','小组交流时，另一组还没有讲完。','抢话情境不能发生在已经正式轮到本组的同一时刻')],
172:[('小心翼翼地穿过了新线','小心翼翼地把新线穿进针眼','穿线动作搭配')],
176:[('妹妹看到家里一个日常现象会连续问，我一开始嫌烦，后来听见她自己提出一种猜测。我们一起找资料验证一小点，写她的好奇，也保留没解开的疑问。','','精确删除复制进正文的整段原卡写作指令，非静默当正文通过'),
     ('一罐可乐','一瓶可乐','后续一直指可乐瓶，容器统一')],
181:[('阳光透过窗帘的缝隙','阳光透过树叶的缝隙','当前视点已在室外广场'),
     ('偶尔，一只小鸟会落在空椅子上，留下一串晶莹的水珠，像是它留下的足迹。','偶尔，一只小鸟会落在空椅子上，椅面原有的水珠在它脚边闪着光，像一串晶莹的足迹。','不把鸟落下写成直接生成水珠，保留比喻')],
182:[('我继续向前走，来到一座小桥下。站在桥上回望','我继续向前走，来到一座小桥下，随后沿步道走上桥面。站在桥上回望','保原卡先桥下，再明确桥面视点的移动')],
185:[('几棵光秃秃的树枝','几根光秃秃的树枝','树枝量词'),
     ('随着时间的推移，天色渐渐暗淡下来，长椅上的薄霜开始融化，化作一滴滴水珠，顺着椅背缓缓滑落。','余晖照到的椅背上，薄霜渐渐化成水珠，缓缓滑落。随着时间推移，天色也暗了下来。','先余晖融霜再入夜，不臆造未知热源')],
189:[('桥洞内的水流声与桥面平处的声音截然不同。','在桥洞附近听到的水流声，与站在桥面上听到的截然不同。','不同的是听声位置，不是桥面上另有流水'),
     ('而桥面上的水声','而站在桥面上听到的水声','保持比较位置一致'),
     ('只见石面上倒映着周围的景色','只见水面上倒映着周围的景色','前文低头看水面，载体错字修正')],
193:[('每当窗外飘过一阵风，石头就会轻轻摇晃，仿佛在诉说着旅行的故事。','每当窗外飘过一阵风，树叶轻轻摇晃，石头却安静地躺着，仿佛在诉说着旅行的故事。','普通放稳石头不因每阵微风摇动，拟人回忆保留')],
194:[('针线包的扣子是一个小小的蝴蝶结','针线包的封口系着一个小小的蝴蝶结','结构改为可解系带，与轻拉打开一致'),
     ('扣上了那个精致的蝴蝶结','重新系好那个精致的蝴蝶结','后续关闭动作一致'),
     ('我学着她的样子，轻轻地从针插中抽出一根针，然后从口袋里拿出一根线，开始练习缝补。','我先从口袋里取线，再由外婆从针插中取针。在她的看护和指导下，我开始练习缝补。','原卡锋利针由成人管理，不改祖孙陪伴主旨'),
     ('我把针线包重新收好','外婆把针收回针插，我把针线包重新收好','收针仍由成人管理，后续物品归位')],
195:[('几个简朴的白色字母“练习本”','几个简朴的白色汉字“练习本”','中文汉字不误叫字母；本篇起首是通顺正文不是标题头')],
196:[('爸爸则在一旁指导，教他们如何让陀螺转得更久。','妈妈接着说，当年是外公在一旁指导，教他们如何让陀螺转得更久。','用转述明确妈妈童年中的爸爸相对叙述者是外公')],
197:[('每次我戴上眼镜后，都会轻轻放入眼镜盒','每次我取下眼镜后，都会把它轻轻放入眼镜盒','同一副眼镜不能仍戴着又放进盒')],
199:[('纸上的墨迹','纸上的铅笔痕迹','普通橡皮不冒称能擦墨水'),
     ('纸屑','橡皮屑','该段记录普通擦改产生的橡皮屑，明确材料')],
}

# Only these proved standalone, exact true titles are removed. A title used as
# a grammatically valid first-sentence subject is deliberately not removed.
TITLE_HEADS = (5,48,52,82,95,110,154,182,183,191,192,193,199,200)
TITLE_CHANGES = {
129:('背起空书包的时候','原正文在教室内发现空包，没有回教室事件；原题单列保留'),
142:('笑着讲完的故事','原卡和正文是笑得停住，没有忘词；更正题名而不新编忘词情节'),
}
EXPLICIT_PREFIX = {
156:('一个故事','那天下午，阳光','审稿明确孤立非正文标头；不是按真实标题自动删除'),
162:('一个故事','那天下午，我和妈妈','审稿明确孤立非正文标头；不是按真实标题自动删除'),
}
DEFERRED = {
166:'明确叙述《格林童话》《白雪公主》；通用剧情不等于已证明伪造，但本批要求无真实书名原创材料。改成原创需重设来源与情节/人物，超出忠实局部轻修，隔离待另行授权和独立复核。',
}


def replace_traced(body, raw, old, new, reason, *, first_only=False):
    """Map explicit normalized spans back to raw, retaining every unedited byte."""
    assert single(raw) == body, 'raw/body mismatch before edit'
    assert old and single(old) == old and single(new) == new
    count = body.count(old)
    if count == 0:
        raise ValueError('missing literal: ' + old)
    trace = []
    # Reverse traversal makes every recorded coordinate relative to the same
    # intermediate original for this operation, without offset ambiguity.
    starts = [m.start() for m in re.finditer(re.escape(old), body)]
    if first_only:
        starts = starts[:1]
    raw_positions = [i for i, c in enumerate(raw) if not c.isspace()]
    old_body, old_raw = body, raw
    for start in reversed(starts):
        end = start + len(old)
        rs, re_ = raw_positions[start], raw_positions[end-1] + 1
        trace.append(dict(normalized_start=start, normalized_end=end,
                          before=old, after=new, raw_start=rs, raw_end=re_,
                          raw_before=old_raw[rs:re_], raw_after=new))
        body = body[:start] + new + body[end:]
        raw = raw[:rs] + new + raw[re_:]
    assert single(raw) == body
    return body, raw, dict(reason=reason, occurrence_count=len(starts),
        before_body_sha256=sha(old_body), after_body_sha256=sha(body),
        before_raw_sha256=sha(old_raw), after_raw_sha256=sha(raw),
        occurrences=list(reversed(trace)))


def apply_edits(source):
    n = int(source['document_id'].rsplit('-',1)[1])
    if n in DEFERRED:
        return None, []
    body, raw, title = source['body'], source['body_raw'], source['title']
    operations = []
    if n in TITLE_HEADS:
        if not body.startswith(title):
            raise ValueError('expected exact true title at beginning')
        body, raw, op = replace_traced(body, raw, title, '',
             '显式删除与原title逐字一致的独立标题头；原raw和原格式fail保留', first_only=True)
        op['kind'] = 'exact_standalone_true_title_removal'
        operations.append(op)
    if n in EXPLICIT_PREFIX:
        old, following, reason = EXPLICIT_PREFIX[n]
        if not body.startswith(old+following):
            raise ValueError('nonprose prefix not bound to exact beginning')
        body, raw, op = replace_traced(body,raw,old,'',reason,first_only=True)
        op['kind'] = 'explicit_reviewed_nonprose_prefix_removal'
        operations.append(op)
    for old, new, reason in EDITS.get(n, []):
        body, raw, op = replace_traced(body, raw, old, new, reason)
        op['kind'] = 'authored_literal_prose_edit'
        operations.append(op)
    if n in TITLE_CHANGES:
        title, reason = TITLE_CHANGES[n]
        operations.append(dict(kind='explicit_title_change', before=source['title'], after=title, reason=reason))
    if not operations:
        raise ValueError('unhandled minor ' + str(n))
    assert not any(x in body or x in title for x in TASK_LABELS)
    assert '\r' not in body and '\n' not in body and len(body) <= 2048
    edited = dict(body=body, body_raw=raw, title=title)
    return edited, operations


def write_jsonl(path, rows):
    path.write_text(''.join(canonical(x)+'\n' for x in rows),encoding='utf-8',newline='\n')


def build(out):
    for path, expected in ((SOURCE,SOURCE_SHA),(REVIEWS,REVIEWS_SHA),(POLICY,POLICY_SHA),(JOBS,JOBS_SHA)):
        if file_sha(path) != expected:
            raise ValueError('frozen source hash mismatch: '+str(path))
    if out.exists():
        raise FileExistsError('refuse to overwrite ' + str(out))
    source_lines = SOURCE.read_text(encoding='utf-8').splitlines()
    sources = {x['document_id']:(x,line) for line in source_lines if (x:=json.loads(line))}
    reviews = [json.loads(x) for x in REVIEWS.read_text(encoding='utf-8').splitlines()]
    jobs = {x['id']:x for x in map(json.loads,JOBS.read_text(encoding='utf-8').splitlines())}
    assert len(sources)==len(reviews)==200
    assert Counter(x['decision'] for x in reviews)==dict(accept=100,minor_edit=80,reject=20)
    assert len({x['document_id'] for x in reviews})==200
    candidates, ledger, deferred, rejects, untouched = [], [], [], [], []
    for review in reviews:
        doc, line = sources[review['document_id']]
        assert sha(doc['body'])==doc['body_sha256']==review['body_sha256']
        job = jobs[doc['document_id']]
        assert sha(canonical(job))==doc['teacher_job_sha256']
        assert job['metadata']==doc['source_metadata']
        assert job['metadata']['scope_policy_sha256']==POLICY_SHA
        provenance = dict(source_document_id=doc['document_id'], original_work_id=doc['source_metadata']['original_work_id'],
            source_file=str(SOURCE.relative_to(ROOT)), source_file_sha256=SOURCE_SHA,
            source_line_sha256=sha(line), source_row_sha256=sha(canonical(doc)),
            source_body_sha256=doc['body_sha256'], source_body_raw_sha256=sha(doc['body_raw']),
            source_teacher_output_sha256=doc['teacher_output_sha256'], source_teacher_job_sha256=doc['teacher_job_sha256'],
            frozen_jobs_file=str(JOBS.relative_to(ROOT)), frozen_jobs_file_sha256=JOBS_SHA,
            source_review=review, source_review_file_sha256=REVIEWS_SHA, policy_sha256=POLICY_SHA,
            source_card_id=doc['source_metadata']['source_card_id'], source_card_sha256=doc['source_metadata']['source_card_sha256'])
        if review['decision']!='minor_edit':
            (rejects if review['decision']=='reject' else untouched).append(dict(**provenance,edited=False,original_decision=review['decision']))
            continue
        edited, operations = apply_edits(doc)
        n=int(doc['document_id'].rsplit('-',1)[1])
        if edited is None:
            deferred.append(dict(**provenance,source=doc,reason=DEFERRED[n],training_ready=False,
                                 disposition='deferred_not_minor_rewritten',independent_review_pending=True))
            continue
        new_id=doc['document_id']+'-minor80e1-'+sha(edited['body']+edited['title'])[:12]
        candidate=dict(document_id=new_id,parent_document_id=doc['document_id'],original_work_id=provenance['original_work_id'],
            grade=doc['grade'],genre=doc['genre'],artifact_scope=review['artifact_scope'],**edited,body_sha256=sha(edited['body']),
            paragraphs_raw=[x for x in re.split(r'\n\s*\n',edited['body_raw']) if x.strip()],
            source_kind='synthetic-with-explicit-editorial-derivation',split=doc['split'],
            source_metadata=copy.deepcopy(doc['source_metadata']),provenance=provenance,
            source_body=doc['body'],source_body_raw=doc['body_raw'],source_title=doc['title'],
            source_quality_flags=doc['quality_flags'], source_original_review_decision='minor_edit',
            stage='edited-candidate-pending-independent-full-prose-review',body_review_pass=False,
            training_ready=False,deployment=False,semantic_review_pending=True,
            editor_is_not_independent_reviewer=True,teacher_raw_is_not_edited=True,
            body_raw_is_editorial_draft_not_teacher_output=True,creative_adaptation=False,
            source_context='opened_development_synthetic_writing_not_blind_or_user_biography')
        # source_metadata is provenance, not rewritten to impersonate a new
        # source card; current title is explicit above and diffed below.
        candidate['provenance']['source_metadata_is_immutable_provenance']=True
        entry=dict(document_id=new_id,parent_document_id=doc['document_id'],grade=doc['grade'],genre=doc['genre'],
            provenance=copy.deepcopy(provenance),source=doc,edited_body=edited['body'],edited_body_raw=edited['body_raw'],
            source_title=doc['title'],edited_title=edited['title'],operations=operations,
            before_body_sha256=sha(doc['body']),after_body_sha256=sha(edited['body']),
            before_raw_sha256=sha(doc['body_raw']),after_raw_sha256=sha(edited['body_raw']),
            before_title_sha256=sha(doc['title']),after_title_sha256=sha(edited['title']),
            complete_raw_unified_diff=''.join(difflib.unified_diff(doc['body_raw'].splitlines(keepends=True),
                edited['body_raw'].splitlines(keepends=True),fromfile='original_teacher_body_raw',tofile='editorial_body_raw')),
            complete_body_unified_diff='\n'.join(difflib.unified_diff([doc['body']],[edited['body']],
                fromfile='original_normalized_body',tofile='edited_normalized_body',lineterm='')),
            complete_title_unified_diff='\n'.join(difflib.unified_diff([doc['title']],[edited['title']],
                fromfile='original_title',tofile='edited_title',lineterm='')),
            editorial_scope='explicit_local_edit_same_characters_events_purpose; not independent semantic approval',
            editor_reread_note='编辑者全文回读原文、编辑稿和改动后全部后文；具体更动依据逐处记录。不替代下一轮独立11项语义审稿。',
            editor_full_text_and_downstream_continuity_reread=True,
            editor_reread_is_not_independent_quality_review=True, independent_review_pending=True,training_ready=False)
        candidate['editorial_receipt_sha256']=sha(canonical(entry))
        candidates.append(candidate);ledger.append(entry)
    out.mkdir(parents=True)
    for name,rows in [('bodies.candidate.jsonl',candidates),('edits.actual.jsonl',ledger),('deferred.jsonl',deferred),
                      ('reject20.isolation-index.jsonl',rejects),('accept100.unchanged-index.jsonl',untouched)]:
        write_jsonl(out/name,rows)
    manifest=dict(source_file_sha256=SOURCE_SHA,source_reviews_sha256=REVIEWS_SHA,policy_sha256=POLICY_SHA,frozen_jobs_sha256=JOBS_SHA,
        source_original_decisions=dict(accept=100,minor_edit=80,reject=20),minor_source_count=80,
        explicit_edited_candidates=len(candidates),deferred=len(deferred),rejected_isolated=len(rejects),
        unedited_original_accepts=len(untouched),creative_adaptations=0,
        by_grade=dict(Counter(str(x['grade']) for x in candidates)),by_genre=dict(Counter(x['genre'] for x in candidates)),
        grade_genre_parent_preserved=True,independent_quality_pass_count=0,training_ready=False,deployment=False,
        exact_true_title_prefix_removals=list(TITLE_HEADS),explicit_other_nonprose_prefix_removals=list(EXPLICIT_PREFIX),
        explicit_title_corrections=list(TITLE_CHANGES),source_teacher_histories_and_raw_unmodified=True,
        editing_is_not_model_capability=True,editor_is_AI_not_human_or_expert=True,
        no_new_practical_document_dates=True,notes=['原100/80/20决策不改，编辑79与deferred1另计。',
            '所有source_metadata/source_card均作为原始冻结来源保留，title更正只在当前候选和diff中显式体现。',
            '同一parent/original_work仅一次独立作品，编辑稿不增加独立来源数。',
            '科普157删除未核解释，留下明确未解问题；不以新断言替代旧科学错误。',
            '166来源边界需要重大改写，隔离而不把真实童话改名冒充原创。',
            '待另一代理/root全文独立复审，当前非正式训练数据。'],
        files={x.name:file_sha(x) for x in sorted(out.iterdir()) if x.is_file()})
    manifest['editor_script_sha256']=file_sha(Path(__file__))
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,default=OUT)
    print(json.dumps(build(parser.parse_args().out),ensure_ascii=False,indent=2))
