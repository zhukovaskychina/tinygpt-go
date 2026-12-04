"""Manual full-text AI judgments plus explicit, non-self-approved local edits."""
import collections,difflib,hashlib,json
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
OUT=Path(__file__).resolve().parent
SRC=ROOT/'data/balanced-writing-v1/body-batch-v9/101-200-full-review-input-v1/first50.full-review.input.jsonl'
EXPECTED='58feddd98a11c70b48eb4141931bc50c62d16052df9d3cb025f49fd08adc5f8c'
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def objsha(x):return sha(canon(x).encode())

# Original content status, full-text reasoning, literal original evidence.
# Format-only corrections preserve content=accept; all candidates require another reviewer.
N={
101:('accept','说明卡直接面向同学，纸花不浇水、先询作者、放回圆圈及给定落款日期齐。土壤/地面为额外场景细节，不当植物养护知识；源未指明土壤存在，最终精确query不应偷加。',['这是一件纸艺作品，不需要浇水','拿起之前请先询问作者同意','手工小组\n五月六日']),
102:('minor_revision','借用请求并未假称邻居已同意，周日晚洗净晾干归还及拒绝方式合适。落款却在指定邻家孩子后新增小明，违反给定字段与不另添身份口径；只删额外姓名。',['请问您方便借给我们吗？','邻家孩子：小明','四月十二日']),
103:('accept','家庭便笺向父母提出约定，九点/地点/三人分工/遇雨取消/早餐确认/署名日期齐；源卡本身给约定，不把我们约定判成伪造外部批准。',['星期日上午九点','爸爸负责带上充足的饮用水','请在早餐时互相确认','孩子\n四月十八日']),
104:('accept','作品说明区分亲眼观察的形状与想象颜色，明确不能导航；创作方法是作品说明内容，没有另写创作经过故事，署名日期符合。虚构公园散步观察不当用户真实经历或版权事实。',['并不是一张可以导航的地图','这些色彩是我心里美好的愿望','小作者\n六月十五日']),
105:('accept','归还时间、两面具一布景、向老师说明旧折痕、排练小组齐，没有冒签老师姓名。尊敬老师并当场向您说明足以支持面向管理者的回条，没有伪造老师签字或已批准的新受众决定。',['两只纸面具和一块布景','已当场向您做了详细说明','排练小组\n十一月十二日']),
106:('minor_revision','鲸鱼笑是图案拟人，不是真动物；拿杯看底回位完整。“把水冲干净，倒空泡沫”受事与动作不清，低年级用语应明确冲杯、倒杯中水。不是认定水无法冲掉的物理错误。',['杯底印着一条小鲸鱼','我把水冲干净，倒空泡沫']),
107:('minor_revision','比掌、印纸、识别和张贴成段，但两人各描一只手的源动作写成两双手且无描轮廓，黑掌纹可有省略蘸色，不据此判不可能。按原卡局部明确描轮廓和两只手，不改家庭事件。',['我们轮流把手按上去，留下黑黑的掌纹','纸上两双大小不同的手']),
108:('accept','手影是灯下表演，近墙更清晰与普通场景相容；小兔鸟虎变化不作真动物，关灯且不触灯泡。无额外事故。',['手离墙越近，影子就越清晰','我们关掉台灯']),
109:('accept','姑姑示范陪伴、我仍没学会且开心，表现活泼，嘴形比泡泡为形象表达而非完整口哨教程。仅呼声闭引号混为ASCII，另列格式小修，不计语义失败。',['只听见“呼——"的一声漏气声','虽然我还是没学会']),
110:('minor_revision','收到停的信号后立刻停止正确，但原卡明确先征同意，正文却趁妈妈打盹直接触碰，缺关键许可。局部补清醒休息与事先问答；不将亲密写成默认允许触碰。',['妈妈靠在沙发上打盹','拿软羽毛碰了碰她的手背','我立刻停下动作']),
111:('accept','眼前网格亮点、风鼓纱、外树模糊完整；小馒头为比喻。玻璃与纱可有不同层次、开口，不凭省略开窗动作就判绝不透风或手绝不可触纱。',['窗纱细细的网格里','像个小馒头','一团团绿和褐']),
112:('accept','两面色纹触感、挂环、挂回及下一次用途完整；铜环可为这块特定搓澡巾的挂件，叮当不是未知清洁治疗机制。两张脸、帮忙为拟人。',['一面是米白色','另一面是浅灰色','轻轻挂回挂钩上']),
113:('accept','手看外形、母亲示范、还回均有。夹住头发之后可日常取下再交看，未明确说始终留头发同时又在另一只手，不把省略交接一律判硬状态错。若求叙事更清楚可重排交还与示范，不作为必要修。',['轻轻放在我手心里','妈妈把一缕碎发拢到耳后，稳稳地夹住','我小心地把发夹还给她']),
114:('accept','纸帽转侧、弟弟扶娃娃坐椅、编出门话及收好闭合。娃娃散步是家中假扮，不声称真生命。',['把帽檐悄悄转到旁边','把娃娃扶到小椅子上坐稳','把纸帽折好']),
115:('minor_revision','早餐颜色和声景适龄完整，但白气把勺柄映亮的连动没有说清光源，源卡明给灯光。局部写白气飘、勺柄在灯光下亮，不把原句武断判为蒸汽自发光科学断言。',['细细的白气往上飘，把勺柄映得亮晶晶的','桌上忽然多了几抹红绿']),
116:('accept','花围裙、洗葡萄、叫摆碗、模仿服务员表现人物，魔术是比喻。还有后混用ASCII闭引号仅格式问题。',['围裙上的蝴蝶结随着转身轻轻晃荡','还有……"','双手叉腰模仿服务员']),
117:('minor_revision','把转动对象写成圆门，并直接说衣服被水推动；应写从圆门看到衣服/滚筒运动，避免编运行机制。湿衣入篮后变干爽不是源卡取衣观察的明确结尾，改观察进篮；不宣称以后空气晾干不可能。另有闭引号格式。',['洗衣机圆门转慢了','里面的衣服被水推着转圈','只看它们怎么变干爽']),
118:('accept','熟蛋、温热不烫、敲剥壳、收小碟及蛋白表面完整；趁热与温热不等于必烫伤，月亮为比喻。',['爸爸把温热的鸡蛋放在我手心里','一片片白白的壳掉进小碟里','剥完的蛋白有点皱']),
119:('minor_revision','气球被拍起又落下，没有无人一直上天。源卡要求碰柜附近就停、挪易碎物，原文仅拨开后仍轮流玩，玻璃杯未移开，缺具体安全动作；局部补先挪开再玩。球瘪可漏气，不仅因未写漏气就判物理不可能。',['旁边那排玻璃杯才没被碰倒','我们轮流拍着玩','气球也瘪了下去']),
120:('minor_revision','指偶套食指表演、问候弟弟、取下收好及区分玩具完整。“手指大小”的开口又说把手伸进去，日常手可代手指，但低年级材料应精确为手指，不升级成物理不可能。阳光味是感受比喻。',['它只有手指那么大','方便我把手伸进去','不是真的朋友在打招呼']),
121:('minor_revision','开头明确剥好的熟栗子，末段同一颗却又剥硬壳，物品状态直接回退。应保留坐好慢吃，不重新长出壳；这是确定局部改，不是热气或暖心修辞错误。',['妈妈把剥好的熟栗子倒进大盘子','轻轻剥开硬壳']),
122:('accept','爸爸协助保留纸花、书签夹书、原创祝福适龄，无姓名。慢拆包装过程未明写，但剪后翻书可省略拆完，不能仅省一步就判未开包装也能穿纸读。源卡慢撕细节部分未落实，单列。',['沿着花边小心翼翼地剪下','愿你的故事像春天一样慢慢长大','我把小花夹进第一页']),
123:('accept','妹妹选择轻揭、排图、请我加星表现兴趣，春天是比喻；未另编礼物价格。未按原卡叫我看还空的页，而写每页挤满，是源细节变体，不当同一正文自相矛盾。',['小心翼翼地撕下来','这是我们的秘密花园','每一页都像是刚种下的春天']),
124:('accept','清洁车走开后在允许区观察轮纹和鞋印，没有追车或报型号。黑轮纹可为阴影和沙纹对比，不凭黑字就确定橡胶染沙机制；波浪为比喻。',['工作人员收拾好工具转身离开后','只敢在允许的地方静静观察','刚才还清晰的纹路好像又变模糊']),
125:('accept','风轻推、安静一声叮当、铃铛满意回挂，完整幻想目标；声像星星亮一下是通感，不是声波发光教材。',['就一下','发出一声清脆的“叮当”','乖乖挂回了门边']),
126:('minor_revision','童话涂海让纸船走明确在画里，不按真实水力判错。但蓝笔对橡皮说我先擦你压旧线，下一句实际橡皮擦，动作委托与人称不清；局部改请你先擦缺口旧线。',['我先把你压在那里的旧线擦干净','橡皮沙沙地转了个圈','纸船在画里欢快地绕行']),
127:('reject_requires_redesign','源卡目标是把问题慢慢说完整再让问号跳回。正文却用因为半句、嫌答案太长、回去补话而仍守半个未讲完故事，核心状态和语言目标颠倒；另加姓名及引号混用。不能只删名字/修引号就冒称目标完成，隔离待重写。',['刚才那句‘因为……\'还没说完呢','可是答案太长了','守着一半没讲完的故事']),
128:('accept','雨画遮猫→换新纸把猫置屋檐→同桌看懂→并排留两张，目标闭合。撕下是从画本取下，不等于撕碎不能保留；未假托名诗。',['于是撕下这张画，换了一张白纸','我把两张纸并排贴在墙上']),
129:('minor_revision','帆布帽外硬内汗带软、深缝线和照片对照可成立。妈妈指着旧照片里的一模一样缺名词受事，局部补那顶帽子。“这帽子比你高”可为母亲逗趣，未据此硬判现实高度，更不擅加具体年龄；爸爸护帽型说法不作为厂家认证。',['妈妈曾指着旧照片里的一模一样','这帽子比你高','我把现在的帽子和照片并排放在一起']),
130:('minor_revision','走近接水再离开有视角变化，冷热清凉可为不同感受不硬判矛盾。但拧开后把盖扣杯口，紧接接水缺清楚开口状态，源卡给握在手里可直接修。敲出水口不据未知龙头型号定绝不可能，另修ASCII闭引号。',['小心翼翼地扣在杯口。水流倾泻而下','杯盖重新盖紧','准备迎接下一轮清凉']),
131:('accept','步道止步、草高低与裸土边界、围绳和警示、继续生长完整。齐膝高可为保留草丛，不凭新铺就推全草必须同一高度；惊起蚂蚁可指惊动，不认定蚂蚁必飞。',['几根细细的低矮围绳横在脚边','这片草地还需要时间慢慢生长']),
132:('accept','洗番茄、沥水、提醒弟弟洗手、分享闭合。卷袖搓手承接洗净要求，虽没重写水龙头不能据此定未洗。清晨露水是湿感比拟，不报营养或重量疗效。',['先把手洗干净','弟弟乖乖卷起袖子，搓了搓小手','我们各自端来一只白色小碟']),
133:('reject_requires_redesign','开头为空信封，随后多段出现真实信纸滑出、折信等，未交代虚拟纸或加纸，空道具与实物状态冲突贯穿动作。源卡本身空信封展开有演示歧义，应先定空封道具动作/虚拟信纸方案，不能删空字就称忠实局部修。第二人称写给朋友可成立，不因此单独定角色失败。',['那个空信封','信纸平整地滑出大半','把信折好，重新再来']),
134:('minor_revision','加图标和左右箭头使玩偶路线清楚，行动目标成立。额外命名小雅违反人物仅关系称呼合同；全篇统一朋友即可，不因故事虚构名字就称真实隐私泄漏。',['朋友小雅','小雅立刻让熊停下','路线清晰得像画在纸上']),
135:('minor_revision','薄雪、木纹和树枝小白点符合刚开始场景；门缝视点可有日常移动，不定硬空间矛盾。尾部我知道等一阵就整门盖住，强断未来超出观察，局部改眼前仍薄；不把访客故事修辞全删或宣称细雪绝不可能积厚。',['只要再等一阵子','把整扇门都盖住','它们还只是小心翼翼的访客']),
136:('accept','成品纸灯罩开关前后颜色与柔光观察完整，原配含在源卡，没有自制或耐火保证。没有复杂电路可指灯罩，光的温度/拥抱为修辞；按开关就准时亮不是声称自动定时。',['配着一个折出弧度的纸灯罩','我伸手去开开关','纸面仿佛活了过来']),
137:('minor_revision','家人回忆戴反纸帽给出笑声缘由，但原卡补一行说明未完成，反写不必解释和只听。可有据局部改为记下已回忆缘由，不能填未知录音对话。爷爷当前摘帽可当前也戴纸帽，未说始终没戴，非明确物品瞬移。',['我想起来了！','有些快乐不用解释清楚','只让那阵带着纸帽摩擦声的笑话']),
138:('accept','橙皮近观、盘影、母亲取一只空缺、退看色与桌布照应完整，未剥橙。咔嚓为场景拟声、盘动是可发生的桌布带动，仿佛滚落并未写真滚地。',['空出了一个圆圆的缺口','我往后退了半步','那块淡蓝的格子布']),
139:('minor_revision','家人陪同坐稳闭眼听并睁眼核来源，未找出的咳声保持未知，目标成立。额外姓名小杰违反称谓合同；疑问里把咳嗽联想成撞到缺线索，可改问是谁咳嗽，不把其疑问误报成已断言受伤。',['那是隔壁班的小杰吗','是谁在跑步时不小心撞到了','那个咳嗽的声音却怎么也找不到']),
140:('accept','爷爷挑刺仍说如有小刺再挑、提醒慢嚼，我递温水回应，人物照顾具体。来喂你可为把肉给孩子吃的口语；按住手可短暂叮嘱而非全程不许拿筷。末句挡住所有危险为亲情夸张，不单凭此追认为鱼绝无刺保证；已明确提醒可能有刺。',['要是还有小刺，爷爷再给你挑出来','慢点嚼','爷爷，喝口水润润嗓子','为我挡住所有危险']),
141:('minor_revision','查旧书、留字典、其他进袋与祝福闭合，没有学校表彰。字典放最上面后明确留下，可省另放桌边动作。唯一必要修是便签新增小雅，改认识的小朋友；不改送书主旨。',['这本还在用，留着吧','给小雅的书，祝她考试顺利','桌上那本留下的字典']),
142:('minor_revision','遇不识叶先拍照观察正确，却在没查前记下名字，违反未知保持；又直接断桂花叶没药用，源禁止无据药用判断。改记录形状、删药用结论，不捏造新的科学事实或查询结果。',['我不太确定它叫什么','这才在备忘录里记下名字','没什么药用价值']),
143:('minor_revision','纸样试脚、向妈妈求助、大小鞋改口袋为灵活做法，非精通裁缝。缝到一半举两只刚做好的鞋，项目阶段措辞含混，可最小改缝了一阵；不把当中鞋改口袋视为工程不可能。',['缝到一半','两只刚做好的布鞋','把它改成小熊的口袋吧']),
144:('minor_revision','售票员耐心动作可用，但父亲持票却叫小朋友问我，受询者偏离源；这张票只够买一楼的票又混淆票作购买凭据。局部改父亲询售票员、该虚构票能参观区域，不声称真实展馆政策。',['爸爸指着胸前的证件问我','这张票只够买一楼的票']),
145:('minor_revision','台阶画本与眼前紫藤光影可用，风吹位置/画本从脚旁到手边可常规省略；永远定格为文艺珍惜不作颜料寿命保证。新增姓名小雅及同一画本叫画布需局部规范，不改花开收笑修辞。',['同桌小雅','此刻我不再盯着画布','画本上的色彩将永远定格']),
146:('minor_revision','竹笼近纹远转店内、成人开盖观察完整，不捏食品制作工艺。底下的却深了去搭配缺损需补许多；为明确遵循源卡不靠蒸汽，改熏暖脸为线外看热气散，不将原来暖感一词单独报告为已烫伤或必在危险近处。',['底下的却深了去','把我们的脸都熏得暖烘烘的','我的目光顺着热气飘进店里']),
147:('accept','短等拍果盘→收手机→让奶奶尝→全家吃饭闭合；未公开家人影像。重复快门可以拍不止一张，不定流程错误。藏照片与敲碗为虚构家庭举动，较刻意但非物品/安全机制错；等一分钟香更浓为期待感受，不硬判化学因果。',['我迅速收起手机','奶奶，您先尝一口这个甜瓜','没有人提起手机']),
148:('accept','已走地标圈出、未知岔口留空、次日请同伴对忆，不捏未知路线。家中同桌来访可省交代，不定空间瞬移；确认风景不同可指记忆差异，仍未补未知岔路。其他人乱补为虚构扩展，最终query不当用户同学真实行为。',['我只画自己脚踩过的地方','旁边留白','谁也没急着填补']),
149:('minor_revision','实际一次贴歪揭起重贴可成立，后却用只要/就能反复与破纸就再也不牢给普遍保证，源禁止。只保留这次成功观察并明确不同纸面不可保证，不凭一次上升材料定律。',['只要没撕坏纸面，就能反复揭下来再贴好','它就再也粘不牢了']),
150:('minor_revision','具体照顾目标成立，但源要求先请家人换椅，正文改为我独自抱下并换座，需按已给源补大人协助；不从四年级读者反推主人公抱不动的硬能力错。坐高凳说站不稳宜改坐不稳。放小碗就不弄洒可为鼓励口语，不单凭其判万能物理保证。',['哥哥，我站不稳','把他从晃悠的高凳上抱下来','我拉着弟弟走到那把带软垫的矮木椅前']),
}

# Explicit new gold changes. No unknown facts are silently supplied; all are grounded in the card
# or in grammatical/format repair. They are not actual rolling/model outputs.
OPS={
102:[('邻家孩子：小明','邻家孩子','只保留题设落款，不增姓名')],
106:[('我把水冲干净，倒空泡沫','我把杯子冲洗干净，倒掉里面的水','明确被冲洗的是杯子')],
107:[('我们轮流把手按上去，留下黑黑的掌纹。','我们轮流把一只手按在纸上，沿着边缘描出轮廓。','遵从原卡描轮廓，不补未知颜料过程'),('纸上两双大小不同的手','纸上两只大小不同的手','数量词与各一只手一致')],
109:[('“呼——"','“呼——”','规范闭引号，非语义失败')],
110:[('妈妈靠在沙发上打盹，手里还攥着半块饼干。我轻轻凑过去，拿软羽毛碰了碰她的手背。','妈妈靠在沙发上休息，手里还攥着半块饼干。我轻声问：“能用软羽毛碰一下您的手背吗？”她笑着点头，我才轻轻碰了碰。','按原卡明确事先征得同意')],
115:[('细细的白气往上飘，把勺柄映得亮晶晶的。','细细的白气往上飘，勺柄在灯光下亮晶晶的。','按原卡区分热气观察和灯光映照')],
116:[('还有……"','还有……”','规范闭引号，非语义失败')],
117:[('“叮——"洗衣机圆门转慢了','“叮——”圆门里的衣服转慢了','把转动观察对象写清，不把门等同滚筒'),('里面的衣服被水推着转圈','里面的衣服转着圈','删未证实的驱动机制，只留观察'),('只看它们怎么变干爽','只看衣服一件件放进篮子里','按源卡以取衣入篮收束，不编即时干燥')],
119:[('我们轮流拍着玩','我们先把旁边的玻璃杯挪开，再轮流拍着玩','原卡给定先挪开易碎物再玩')],
120:[('方便我把手伸进去','方便我把食指伸进去','低年级明确动作尺度，不将日常手代手指升级硬错')],
121:[('我脸一红，乖乖坐下，轻轻剥开硬壳。金黄的果肉冒着热气，咬一口甜丝丝的，心里暖洋洋的。','我脸一红，乖乖坐下，拿起那颗剥好的栗子慢慢吃。咬一口甜丝丝的，心里暖洋洋的。','剥好的同一颗不能再剥硬壳；保坐好慢吃')],
126:[('我先把你压在那里的旧线擦干净','请你先把缺口那里的旧线擦干净','明确请橡皮擦旧线，后续施事不变')],
129:[('妈妈曾指着旧照片里的一模一样','妈妈曾指着旧照片里的那顶帽子','补齐所指对象，不捏具体年龄')],
130:[('“哗啦——"','“哗啦——”','规范闭引号'),('小心翼翼地扣在杯口','小心翼翼地握在手里','按原卡保持杯口敞开接水')],
134:[('朋友小雅','朋友','只用关系称呼'),('小雅','朋友','全篇称呼一致，不添加姓名')],
135:[('我知道，只要再等一阵子，这些细碎的粉末就会连成片，把整扇门都盖住。','我不知道雪还会下多久，只想再看一会儿门前这些细小的白点。','删未来必然盖满的断言，保眼前观察')],
137:[('有些快乐不用解释清楚，听着就够暖和了。','把刚才想起的缘由记下来，以后听时就不会忘啦。','按原卡补说明，非编未知对话'),('我们重新按下播放键，不再纠结那段模糊的对话，只让那阵带着纸帽摩擦声的笑话，在房间里继续回荡。','我们给录音补上一行说明：“聚会时，爷爷戴反了纸帽，大家笑了起来。”再按下播放键，那阵笑声又在房间里回荡。','只记录家人已回忆的缘由，完成源卡留说明')],
139:[('那是隔壁班的小杰吗','那边有人在跑步吗','删除额外姓名，不虚造已确认身份'),('是谁在跑步时不小心撞到了','那几声咳嗽是谁发出的','保持来源未知，不从咳声推撞伤')],
141:[('给小雅的书，祝她考试顺利。','送给认识的小朋友，祝你考试顺利。','仅去新姓名，保原祝愿与送书事件')],
142:[('这才在备忘录里记下名字','这才在备忘录里记下叶片的样子','尚未查明名称，只记观察'),('没什么药用价值，','', '删除无据药用判断，不替换成另一未知事实')],
143:[('缝到一半，姐姐突然停住','缝了一阵，姐姐突然停住','只澄清项目阶段，不宣称工艺结构错误')],
144:[('“小朋友，这张票能进二楼吗？”爸爸指着胸前的证件问我。我摇摇头，声音有点小。','“这张票能进二楼吗？”爸爸拿着儿童票问售票员。我站在旁边听。','按原卡家人询售票员，施受事清楚'),('这张票只够买一楼的票，想上去得另外买。','这张票能在一楼参观，想上二楼需要另外的票。','澄清虚构展览使用范围，不把票当购买票的钱')],
145:[('同桌小雅','同桌','只用源关系称呼'),('不再盯着画布','不再盯着画本','同一物品名称一致')],
146:[('底下的却深了去','底下的却深了许多','修补比较搭配'),('把我们的脸都熏得暖烘烘的','我们站在候餐线外，看着热气慢慢散开','按原卡明确观察距离，不宣称原稿必已烫伤')],
149:[('这种有背胶的纸胶带真神奇，只要没撕坏纸面，就能反复揭下来再贴好。不过，如果不小心把纸皮扯破了，它就再也粘不牢了。','这一次，纸胶带重新贴稳了。我以后使用时还得轻一点，不能保证每种纸面都能这样揭起重贴。','保这次观察，删反复无损和破纸必不粘的普遍保证')],
150:[('哥哥，我站不稳','哥哥，我坐不稳','坐高凳的当前姿态'),('妈妈正忙着往桌上端热汤，没注意到这边的动静。我连忙跑过去，一把扶住弟弟的胳膊，把他从晃悠的高凳上抱下来。','妈妈正往桌上端热汤。我连忙请她先放好汤，再帮弟弟从高凳上下来。','原卡已授权请家人协助，不从读者年级推身体能力'),('我拉着弟弟走到那把带软垫的矮木椅前，轻轻把他按上去。','妈妈换来那把带软垫的矮木椅，我扶着弟弟慢慢坐好。','完成家人换稳椅的原卡动作，保主人公参与照顾')],
}
REFS=[{'url':'https://www.lg.com/us/support/help-library/lg-front-load-washer-noise-the-washing-machine-makes-a-squeaking-noise-when-it-stops--20154713289523','provider':'LG official support','accessed':'2026-12-04','claim_used':'电机带动滚筒；不把圆门称作转动的滚筒。','limits':'仅支持门与滚筒区分，不据此详解本虚构未知机型全部机制。'}, {'url':'https://www.samsung.com/in/support/home-appliances/samsung-front-load-washing-machine-how-to-unlock-the-door/','provider':'Samsung official support','accessed':'2026-12-04','claim_used':'运行有水时门锁闭；取衣需停稳并允许开门。','limits':'不把机器停下取湿衣就推成已经烘干。'}]

assert sha(SRC.read_bytes())==EXPECTED
rows=list(map(json.loads,SRC.read_text(encoding='utf-8').splitlines()))
assert len(rows)==50 and {r['sequence'] for r in rows}==set(N)==set(range(101,151))
cache={}; reviews=[]; edits=[]; isolated=[]
for r in rows:
    seq=r['sequence'];j=r['job'];m=j['metadata'];raw=r['raw'];b=r['body_raw']
    assert sha(b.encode())==r['body_raw_sha256'] and b==raw['raw_text']
    assert objsha(j)==raw['job_sha256'] and objsha({'system':j['system'],'prompt':j['prompt']})==raw['input_sha256']
    for path_key,sha_key,identity,payload in [('source_jobs_file','source_jobs_file_sha256','id',j),('source_raw_file','source_raw_file_sha256','job_id',raw)]:
        path=ROOT/r[path_key]
        if str(path) not in cache:
            assert sha(path.read_bytes())==r[sha_key]
            cache[str(path)]={x[identity]:x for x in map(json.loads,path.read_text(encoding='utf-8').splitlines())}
        assert cache[str(path)][j['id']]==payload
    verdict,why,quotes=N[seq];assert all(q in b for q in quotes)
    only_format=seq in (109,116)
    review={'sequence':seq,'parent_document_id':m['original_work_id'],'title':m['title'],'grade':m['grade'],'genre':m['genre'],'artifact_scope':m['artifact_scope'],'grade_means_reader_not_character_age':True,'reviewer':'legacy_review AI independent of source card/body author; not human expert','reviewed_at':datetime.now().astimezone().isoformat(),'source_file':str(SRC.relative_to(ROOT)),'source_file_sha256':EXPECTED,'source_row_sha256':objsha(r),'source_job_sha256':objsha(j),'source_input_sha256':raw['input_sha256'],'source_body_sha256':r['body_raw_sha256'],'source_job':j,'source_raw':raw,'body_raw':b,'source_raw_file':r['source_raw_file'],'source_raw_file_sha256':r['source_raw_file_sha256'],'source_jobs_file':r['source_jobs_file'],'source_jobs_file_sha256':r['source_jobs_file_sha256'],'all_source_card_job_and_body_read':True,'original_content_verdict':verdict,'original_editorial_verdict':'minor_revision' if only_format else verdict,'format_only_not_content_failure':only_format,'reason':why,'evidence':[{'quote':q,'start':b.index(q),'end':b.index(q)+len(q)} for q in quotes],'image_input_needed':False,'source_is_text_scenario_not_visual_input':True,'raw_paragraphs_preserved':True,'source_unchanged':True,'teacher_eos_is_not_content_approval':True,'references':REFS if seq==117 else [],'training_ready':False,'deployment':False,'new_independent_work_count':0}
    reviews.append(review)
    if verdict.startswith('reject'):
        isolated.append(review); assert seq not in OPS
    if seq in OPS:
        current=b;ops=[]
        for old,new,reason in OPS[seq]:
            count=current.count(old);assert count>0,(seq,old)
            before=current;current=current.replace(old,new)
            ops.append({'before':old,'after':new,'count':count,'reason':reason,'before_body_sha256':sha(before.encode()),'after_body_sha256':sha(current.encode())})
        assert current!=b
        assert not any(t in current for t in ['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']) and '\r' not in current
        edits.append({'sequence':seq,'parent_document_id':m['original_work_id'],'title':m['title'],'grade':m['grade'],'genre':m['genre'],'artifact_scope':m['artifact_scope'],'source_card':m['content_brief'],'source_job':j,'source_job_sha256':objsha(j),'source_input_file_sha256':EXPECTED,'source_input_row_sha256':objsha(r),'source_raw_record_sha256':objsha(raw),'original_body_sha256':sha(b.encode()),'body_raw_sha256':sha(current.encode()),'original_body':b,'body_raw':current,'operations':ops,'full_unified_diff':''.join(difflib.unified_diff(b.splitlines(keepends=True),current.splitlines(keepends=True),fromfile='original',tofile='local-editorial-candidate')),'author':'legacy_review AI','edit_kind':'explicit bounded local editorial gold, not teacher original output','independent_review_pass':False,'independent_fulltext_review_required':True,'original_content_verdict_unchanged':verdict,'format_only_edit':only_format,'source_grade_genre_scope_retained':True,'training_ready':False,'deployment':False,'new_independent_work_count':0})

def write(name,data):
    p=OUT/name
    with p.open('x',encoding='utf-8',newline='\n') as f:
        for row in data:f.write(canon(row)+'\n')
    return {'file':name,'rows':len(data),'sha256':sha(p.read_bytes())}
files=[write('original-reviews.actual50.jsonl',reviews),write('local-edits.candidate.jsonl',edits),write('isolated.original2.jsonl',isolated)]
manifest={'input_sha256':EXPECTED,'source_rows':50,'source_sequence_range':[101,150],'reviewer_is_source_author':False,'original_content_counts':dict(collections.Counter(r['original_content_verdict'] for r in reviews)),'original_editorial_counts':dict(collections.Counter(r['original_editorial_verdict'] for r in reviews)),'format_only_sequences':[109,116],'local_candidate_count':len(edits),'local_candidate_author_self_approved':False,'isolated_sequences':[127,133],'source_grade_counts':dict(collections.Counter(r['job']['metadata']['grade'] for r in rows)),'source_genre_counts':dict(collections.Counter(r['job']['metadata']['genre'] for r in rows)),'full_source_files_job_input_body_hashes_verified':True,'files':files,'new_independent_work_count':0,'training_ready':False,'deployment':False}
with (OUT/'manifest.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(manifest,ensure_ascii=False))
