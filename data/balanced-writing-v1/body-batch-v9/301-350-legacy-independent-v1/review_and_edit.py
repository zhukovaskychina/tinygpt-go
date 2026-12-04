import collections,difflib,hashlib,json
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
OUT=Path(__file__).resolve().parent
SRC=ROOT/'data/balanced-writing-v1/body-batch-v9/301-400-full-review-input-v1/first50.full-review.input.jsonl'
EXPECTED='0f366ef32364cb1123f9fbac135e3ec225a2cb0f36b8e44a73a7d6d7802cb036'
def sha(x):return hashlib.sha256(x).hexdigest()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def objsha(x):return sha(canon(x).encode())

# Complete prose was read before these manual notes. Axes keep source/format/actual
# semantic defects separate. A different but coherent story is not a science failure.
# tuple: content verdict, issue axes, complete-reading reasoning, literal evidence.
N={
301:('accept',['source_observation_only','format_markdown'],'记录保留叶破口、未见虫、原因未知，未把未见虫当绝无虫害。但添加风吹猜因与一周日排班，超出只记已见/下次继续观察。标题加粗违纯文本，另修；不是判风吹叶破绝不可能。',['暂时没有发现明显的虫子','可能是风吹所致','接下来的一周内，每天中午轮流查看']),
302:('accept',[],'完整申请末明确先回复、获许可再执行。前面预留区域处于我们计划的语境，可读拟申请保留的区域，不因一个预留词忽略全文而硬判已批准。三张/草稿标/周三课后/署名日期齐。',['待得到您的许可后，我们再按此执行','创作小组\n六月七日']),
303:('accept',['source_unprovided_broadcast_event'],'共同四人和原一人归属更正正确，但卡只给原稿错误，正文添今天广播已经播出；应保原稿范围，并明核实对象组长，不将稿件状态扩成已广播的既成事实。',['在今天的广播节目中','该小组的四位同学共同讨论','广播小组\n五月十日']),
304:('accept',[],'二人、家长、四月十日、四月二十日14点社区活动室齐，只确认自家可到场，没有替主办方确认名额。收到通知是虚构报名回条的合理来由，不推为已获名额。重复题设活动安排不等于捏造新字段。',['我们二人愿意参加','并确认届时可按时到场','家长\n四月十日']),
305:('local_revision',['condition_state','source_teacher_gate','source_signature'],'未回复被标成不同意，将未知意愿变明确否；执行不录是对的，但状态标签应只是未视为同意。缺老师收确认后再录的门，落款也非指定节目小组；局部依源修，不编谁已接受。',['将视为不同意','只有收到所有参与者的明确确认后','节目筹备小组']),
306:('accept',['source_count_unit','source_signature','source_unprovided_status'],'三次借出被写成两件/一件，不保证每次是不同物；按时归还/状态良好也未提供，忘填时间被细化成归还时间。只保三笔记录状态及原约明天，不把未还说丢；指定落款记录小组却写探索小队。',['共记录三次借出','其中两件物品已按时归还，状态良好','具体的归还时间','探索小队\n四月八日']),
307:('accept',['source_exact_time','reader_grade_not_recipient_grade'],'自愿、家人同意、完整适龄、先登记、可能不全收正确。但新增12:00—12:40未经给定；读者三年级不等于被通知班级真实年级，改回适龄。',['适合三年级阅读的书籍','（12:00—12:40）','不强制每位同学参与']),
308:('accept',[],'边圆、压纹、干湿观察和沥水回位成立。变胖为孩子疑问、皮肤为香皂拟人，湿后沉甸甸可为具体手感，不凭主观形容推定已宣称吸水增重定律；无品尝或治疗。',['边角被手磨得圆圆的','湿漉漉的香皂变得沉甸甸的','放回沥水的格子里']),
309:('accept',[],'车停门开、人下车、树窗影、母子等下一班完整。黄线外未给图或站台布局，不直接判必在车道；站稳等车为上下文安全。只写下车片段未写上车，卡先下后上未全呈现，非内容硬错。',['车轮声停了','我们乖乖站在黄线外，等着下一班车来']),
310:('accept',[],'纸箱色形、等候与手推车、人影变化，无读拍身份信息或随手拿包。妈妈认自家包为虚构家人知识；车走后光亮可因遮影挪开，不当车轮发光。风与人影并置不硬拆为风驱动人的物理断言。',['妈妈指着最上面那个大箱子说：“那是我们的。”','把那片空地又照亮了一角']),
311:('accept',[],'母亲指导、搓泡、顺流冲走、擦干掌心闭合。泡像鱼是比喻，香喷喷为这次感受，不教泡越多越净，也不把肥皂香当治疗。',['又顺着水流跑走了','最后用毛巾擦干']),
312:('accept',['format_only'],'弟弟干地叶船假乘客、问停纸片、掌心承载想象均明确。地板到掌心可拿起的日常省略，不硬判瞬移。仅ASCII闭引号小修。',['“哗啦——"','却离真正的水边很远很远']),
313:('accept',[],'收雨衣出干叶、放纸、晾衣、家人不同回忆后承认想不起，未知保持正确。爸爸否认和孩子初忆并存是生活误忆，不当全知旁白同时断两件真。卡说前一天捡，成文更不确定，单列来源覆盖变体。',['昨天上学路上捡的','昨天你走得急','既然想不起来']),
314:('accept',[],'蹲近看沙草/斜叶/脚印停沙，再退看整圈，不踩草不全认一种植物。退两步与原卡一步为普通动作量变体，不当规则错误；草守护为拟人。',['脚印，却都停在沙地上','我退后两步']),
315:('accept',[],'布偶有坐躺、耳垂、风车和店主收兔场景适龄。掀蓝桌布可为另揭盖布的合理小情节，未明确所有物只能在同层；不强判桌布不可能露褶。源卡收兔后露桌布变成掀布小事，单报未严格全槽。妈妈想摸未实际擅拿，不新增护理风险门。',['店主爷爷连忙把一只兔子收进怀里','才掀开盖着的蓝格子桌布']),
316:('accept',[],'纸巾折尖桌摆、另纸画门并旁放、亲子小游戏闭合，没有用火；门未真贴帐篷是源已给方式。',['用笔画了一扇小门摆在旁边','它像一座白色的小帐篷']),
317:('accept',[],'常温水轻碰杯、家人分享心情、喝水适龄，没有酒或强灌。水甜可为甘甜感受/开心通感，塑料碰另一杯亦可拟叮声，不硬判材料发声错。只有妈妈说具体小事，源各说一件未全呈现，另列覆盖。',['塑料杯底轻轻撞在妈妈杯沿上','甜味顺着喉咙滑下去']),
318:('accept',[],'奶奶压帽后问挡眼、我摇头、她自觉好看出门动作连贯；向下压不必等于挡眼。没有病情。原卡问好不好看换成问挡眼，是对话变体，非人物错位。',['挡住眼睛了吗','我摇摇头','奶奶笑了']),
319:('accept',[],'蓝塑漏斗宽口细管、豆子入瓶、帮扶收好，细管相对大口并不意味着豆子一定过不去。等变轻可指豆全流尽后，不凭未写空字假定剩豆进抽屉。未泛保任何材料。',['豆子顺着细管','等它变轻了，就把它轻轻放进抽屉里']),
320:('accept',[],'两宽两窄摆框、爸爸裁边、贴牢背注、自作纸框桌上展示完整。纸框可倚靠或有简单支撑，未给图像，不因未写支脚就硬判不能立。',['自己做的纸框','端正地立在书桌一角']),
321:('accept',[],'汤匙明确只作玩具、假米饭加引号、收玩具盒不混厨房。木屑可为表面细尘，不未经证据新增破损伤人风险；卡不再盛饭与成文从未盛过为历史表述变体，不能假报全部源历史一致。',['专门给娃娃做饭用的','小瓷碗里的“米饭”','不会去厨房打扰真正的餐具']),
322:('accept',[],'收包装纸、自己编调、请我先拍两下、继续理带互动体现轻松。安静花店仍有轻哼和纸响是常见相对安静表达，不硬判自相矛盾。',['一段自编的小调','你先拍两下，我接着唱']),
323:('accept',[],'软熟豆腐夹散不闯大祸、换勺稳舀食用闭合。趁热是温食口语，不等于必须滚烫，不编温度伤害或额外食品风险。',['筷子尖刚碰到','妈妈笑着递来一把圆圆的小勺']),
324:('local_revision',['wording','format'],'互学猫步、爸爸调整认真、无身体嘲笑清楚；抢我的姿势搭配生硬，改学姿势，不说真的能抢走物理姿态。先一段无声后双人沙声可先后不同。另修闭引号。',['“喵——"','又凑过来想抢我的姿势']),
325:('accept',[],'外婆卷一点停住，上横纹下露盆与光影对照，只有成人碰绳；梦、金粉、日子流过去为修辞，不是帘子生长。',['上面还留着细细的横纹','外婆不再动']),
326:('accept',[],'圆磁贴图案、金属门吸附、挪夹便条完整，无所有材料吸附/取下丢图案。妈妈我想未明写回应，但卡已有允许情境，可省答复；不冒称正文有同意台词。牛奶盒旁未给家庭布局，不能按通常奶盒在冰箱内就定贴失效。',['紧紧吸在银色的金属门上','夹进一张写着“记得喝奶”的便条']),
327:('accept',[],'阿姨问帮忙后扶门到两人过、再做己事，友善场景成立；卡得到回应未在正文写出，不因日常省略就造未经许可帮忙的道德失败。门始终没弹开可指没失控回弹，未定门必须闭着才能过。',['要帮忙吗','直到我们完全穿过门槛']),
328:('accept',[],'师傅盘收螺丝、分次取装、末检盘无遗漏体现细致。修完车为结束本次维修，不等于已排除全部未知故障；成人指弹入盘是可行特定动作，不写成给孩子的教程。',['从盘里逐个挑出对应的螺丝','确认没有遗漏任何细小的东西']),
329:('accept',['source_goal_not_achieved','format'],'作为一次仍晚了的童话可读，但源目标傍晚早祝福未达到：大家又已睡、最后只梦练明天。局部依卡改尚醒时先说，不能把编辑版追认为原教师已成功。花会说话合瓣是明示幻想，不作植物生理知识。',['嘘，大家都睡着了','在梦里继续练习明天的问候','“叮铃铃——"']),
330:('local_revision',['wording_classifier','unsupported_dialogue_history','source_echo_ending'],'晾伞后帽坐、画里合影与各收基本成立，一把纸帽量词应一顶；谢谢陪淋雨在已写情节欠来由，应明确谢陪合影，不硬断他们过去绝没同行。末谁也没提能挡雨是题卡负约束回声，局部删保自然睡收。',['一把轻飘飘的纸帽','谢谢你陪我淋雨','谁也没提那顶纸帽以后能不能继续挡雨']),
331:('accept',[],'书页给空白位、书签安夹、次日守原页完成幻想。跳回原位可为同页角到字边，不必认成跳错页；紧紧夹住是拟人主动写法，不是实际书签机械结构。',['停在那片白白的地方','第二天，当小主人翻开书找故事时']),
332:('accept',[],'空桶水痕、木色、竹影和成人提醒后退只看，未踩桶猜年代。一圈圈木板可为本特定构造或观察分区，不据常见桶形宣布所有横环绝无可能；昨日雨记为虚构背景，不当实物年代推断。',['桶里连一滴水都没剩','退后一步','浅水景边']),
333:('local_revision',['unsupported_specific_function','unsupported_material_guarantee'],'源只给握处小孔，正文把指卡孔防滑当用途；可能存在这种设计但本来源未证，不应认证。尾不会烫手也超出软面团这次观察，改按指导刮下，不宣称所有塑料高温安全。一面/另一面表边缘宜规范一边/另一边。',['手指能正好卡进去，这样用力时手就不会滑','我学着老师的样子，捏住那个小孔','也不会烫手']),
334:('accept',[],'砖沿像尺、步道弯、转角观察，无测量数值。刚才觉得直而此处柔弧可为先前错觉或真实稍弯在不同视点的感受，不把像直尺硬升级为已确认绝对直线再用投影几何判错。',['像一把直尺','刚才觉得分明的直线','不踩进花坛']),
335:('local_revision',['unsupported_specific_storage_mechanism'],'柔面弧架戴取和接缝观察可用；收时铁丝缩夹层、变窄长条为未经源给具体内部收纳结构，宜只保卡的两边合拢。不宣布此类设计绝不可能。挡风暖耳和拥抱感不当完全隔音或防一切冻伤。',['那根弧形铁丝就会乖乖地缩进夹层里','变成了一条窄窄的长条']),
336:('accept',[],'上两层亮下暗、书脊、书挡光影与妈妈告知别灯关了成立。未另外演按开关可完成时已告知；书挡映画册影可为混合轮廓与光影修辞，不凭微风下影动推重木必摇摆。卡书挡短影变成长影单列，不作全屋无影主张。',['下面的书脊只露出模糊的轮廓','别处那盏大灯关了','只有这一方小小的光亮']),
337:('accept',[],'请停、正常吸吐再短句、问同伴准备好再接，尊重节奏。不是憋气或一次治紧张，三个深呼吸为普通人物建议，不擅立医疗或专业表演风险新门；被掐脖为形容急声，无现实暴力事件。',['长长地吸了一口气，再缓缓吐出来','准备好了吗','先喘口气，再说话']),
338:('local_revision',['incorrect_matching_reason'],'翻袜配对及互助可用，但脚尖一左一右就不是同双的理由不成立；需摆同方向再看花纹，后文本来给花纹不同可保。干净袜暂回洗衣篮可作待配篮，不凭篮名就编成脏物污染风险。',['这只的脚尖是朝左的，你那只朝右，它们不是同一双','原来花纹不一样啊']),
339:('accept',[],'一本薄书、车上读和纸条标、睡前问疑后晨起继续，人物安排适龄。给你讲讲可以先介绍自己疑惑再问，不强判必须已懂。源坐车休息/睡前各读一段未全写，按实际正文另题，不因车辆晃动额立护理风险。',['等会儿到了再给你讲讲','这里就是我想问你的地方','第二天清晨']),
340:('accept',[],'厚纸盒手画信封、按大小卡片、抽一张放回合盖闭合，无地址或自动寄信。手绘画重复词为小风格瑕疵，未必必要修；严丝合缝为摆齐描摹，不机械断大小不同卡片绝不能收齐。',['按着大小整整齐齐地躺着','再合上盖子']),
341:('accept',[],'巷行转弯天空变宽和衣线形态，家人伴行，无攀摸。阳光把晾衣绳拉直可为显出轮廓的拟人，不单凭此当光施力机械学；树惊麻雀为场景，未编年代。',['那道狭窄的蓝天瞬间拓宽','把晾衣绳拉得笔直']),
342:('local_revision',['temperature_state_wording','unsupported_reward_volume_detail'],'常温杯却冒热气与后面很凉口感叠置，需去无根据可见热气，不说常温水没有蒸发。奖励未铺垫且一口后半杯数值没交代，可去无必要细节，保喝一口继续。很凉可为相对口腔温度感受，不硬判常温与凉矛盾。',['那杯常温水还冒着细微的热气','我抿了一小口','我没有急着去拿奖励','已经空了一半的水']),
343:('accept',[],'另纸示范而不代画、最后递笔让选择体现帮助分寸。未先问想不想建议、点头没明确选擦/留，均另列卡覆盖缺项；不擅替角色选一种。遮点比较是此人主观观察方法，不未经专业核实硬断效果绝不可能，也没强称每张脸一样。',['现在你决定','要擦掉重画，还是就这样留着当个特别款','她没有替我完成最后一笔']),
344:('deferred_reframe',['source_scene_replaced','purpose_process_requires_review'],'整篇是笔泡桶中，末让水分散尽回挺，与源已洗净分开放、旁边清水/晾干静景差异大。水蒸发最终能干并非物理绝不可能；本稿目的和所需时长未清，不能把泡着多待当已验证晾干课程。需重构或明确另题再审，不假装几处词替换仍忠实轻修，也不凭未知画具护理风险硬拒。',['笔毛被清水泡得柔软','桶里的水渐渐少了','这些笔需要在这里多待一会儿，让水分彻底散尽']),
345:('accept',[],'家人车、不同石色浅轮痕、遮影挪开到空地，没跑车道。未知白线区域用途不按日常某车位布置推具体违法；路更干净可为宽敞整洁的口语，非车移必物理清洁定律。',['专门留给自行车的石子停车位','我们推着车慢慢离开','那块空地重新变得完整']),
346:('accept',['source_new_name','format'],'图形不同讨论、再听留两图，没有把某图当唯一科学测量。声流动非点是同伴先前意见，结尾明确每人不同图，不单句当波动学错误。新增小雅及闭引号需局部规范；未写私话，集市环境声不当然是私人录音。',['同桌小雅','每个人心里的图画都不一样','“叮铃铃——"']),
347:('accept',[],'奶奶找布不便→旧布缝大兜→装布试用，孩子只递不拿针，习惯通过动作表现。初找不到不等于之后绝无可能找回，小片出现可为整理找到的日常省略，不新增必须写失物全流程的门。',['我在一旁递上剪好的小布片','把刚才找不着的小布片、几颗纽扣全塞进去']),
348:('accept',[],'母亲确认备用、成人开门递茶、孩子让位问好，具体准备成立。门垫/鞋架/地面可有整理挪鞋或架底近地的日常省略，未明确锁定同瞬两地，不硬判复制拖鞋。源空鞋架位置说法可更清楚，现留覆盖注释，不自行重写。',['妈妈点点头','爸爸刚打开门','那里只留了一双干净的拖鞋','顺势看向地面']),
349:('accept',['source_new_names','source_nonexclusive_evaluation_clarity'],'不同结尾两人观点和教师不宣布唯一成立，但额外名字违称呼合同，问号对一版/勾另一版又易被读为已判正误，宜圈两个关键词不偏向。源问与前文如何接上未落实，可据成文另题；不为卡强造未知故事前文。',['小杰','李老师','后排的小雅','在小杰的“大哭”旁画了个问号，又在小雅的“转身”旁打了个勾']),
350:('local_revision',['unsupported_quantity_muddiness_rule'],'分格、少放、清洗晾干后收起顺序正确；老师说多放容易混浊没有说明混色条件，不能从量大本身推出必浑，改回源的少量取色。具体本碟干块可被水清洗，未给颜料型，不反向一概说所有干料不能溶，也不新增环境/护理风险门。',['颜料要少放，多了容易混浊','等待它彻底晾干']),
}
OPS={
301:[('**关于十月中旬绿萝叶片异常情况的观察记录**','关于十月中旬绿萝叶片异常情况的观察记录','标题纯文本'),('目前，造成叶片破损的具体原因还不清楚，可能是风吹所致，也可能是其他因素。为了查明真相，请各观察小组成员在接下来的一周内，每天中午轮流查看该叶片的变化情况，并记录新的发现。','目前，造成叶片破损的具体原因还不清楚。下次继续观察这片叶子的变化，并记录新的发现。','只保所见与给定后续观察，不增猜因和排班')],
303:[('在今天的广播节目中，我们介绍了一幅优秀的合作纸画作品。经核实，原广播稿中将该作品描述为“由组长一人制作”存在事实错误。','现对原广播稿中一处内容作出更正。我们已向组长核实，原稿将合作纸画描述为“由组长一人制作”存在事实错误。','卡给原稿错误与向组长核实，不额外宣布已播出'),('现对广播内容进行更正','现对原稿中的内容进行更正','状态范围一致')],
305:[('节目筹备组','节目小组','给定组名'),('若你同意，请在下方签名栏签字确认。','若你同意，请向老师回复“同意”。','明确可操作确认，不引用未提供签名栏'),('若你不同意，无需做任何标记，我们将默认不收录你的部分。','若你不同意，请回复“不同意”，我们不会录制你的部分。','不把拒绝和未回复混成一个状态'),('特别说明：未在规定时间内回复的同学，将视为不同意，不会进行录制。','特别说明：未回复不视为同意，不会进行录制。','未知不是已拒绝，不编回复时限'),('只有收到所有参与者的明确确认后，我们才会正式开展录音工作。','老师收齐确认后，我们才会按明确同意的范围安排录音。','落实老师收确认后才录，不假造任何人已同意'),('节目筹备小组\n六月一日','节目小组\n六月一日','指定落款')],
306:[('“探索小队”活动小结','小队活动小结','不给小队额外起名'),('目前，其中两件物品已按时归还，状态良好；剩余一件物品将严格按照原定约定，于明日归还','目前，其中两次借出已有归还记录；剩余一次按原约定于明日归还','次数不偷换件数，不加按时/完好验收'),('具体的归还时间','时间','题设未指借出或归还时间'),('探索小队\n四月八日','记录小组\n四月八日','指定落款')],
307:[('适合三年级阅读的书籍','适龄书籍','读者年级不偷作捐书班级年级'),('下周二午间（12:00—12:40）','下周二午间','不编精确时段')],
312:[('“哗啦——"','“哗啦——”','格式闭引号，不计内容失败')],
324:[('“喵——"','“喵——”','格式闭引号'),('想抢我的姿势','想学我的姿势','修用语搭配，不改趣味模仿')],
329:[('“叮铃铃——"小虫','傍晚，“叮铃铃——”小虫','按原卡早于邻居睡时提醒，并修引号'),('“嘘，大家都睡着了，我小声一点。”','“邻居们还没睡，我先轻轻说声晚安。”','落实原卡本次提早问候；这是新gold，不追认原样成功')],
330:[('一把轻飘飘的纸帽','一顶轻飘飘的纸帽','量词'),('谢谢你陪我淋雨','谢谢你陪我合影','仅感谢本文已发生合影，不替角色添未写共同淋雨历史'),('两人各自安睡，谁也没提那顶纸帽以后能不能继续挡雨的事。','两人各自安睡。','删除题卡负约束回声，保自然收尾')],
333:[('它有一面平平的，另一面微微弯着','它的一边平平的，另一边微微弯着','明确原卡说边缘'),('最特别的是手握的地方，钻了个小孔，手指能正好卡进去，这样用力时手就不会滑。','手握的地方有个小孔，我也仔细看了看。','保可观察部件，不认证未知孔位防滑用途'),('我学着老师的样子，捏住那个小孔。','我学着老师的样子，握好刮板。','按源指导操作，不指定未知孔位握法'),('它不会像刀子那样把面团切坏，也不会烫手。','刚才沿着盆边轻轻一刮，那点软面团就下来了。','保本次使用观察，不加不烫手材料保证')],
335:[('若是把它们对折收起来，那根弧形铁丝就会乖乖地缩进夹层里，整副耳罩便变成了一条窄窄的长条，方便塞进书包侧袋。','收起时，我把两边相对合拢，再放回原处。','只保原卡给定合拢，不认证内部缩进结构')],
338:[('“别硬拉，看看脚尖朝哪边。”我蹲下身，指着袜跟说，“这只的脚尖是朝左的，你那只朝右，它们不是同一双。”','“别硬拉，先把袜口翻平。”我蹲下身，指着袜跟说，“把它们摆成同样的方向，再看看花纹是不是一样。”','用已给花纹差异核对，不以左右方向直接判非同双')],
342:[('桌上那杯常温水还冒着细微的热气，是我特意倒好的。','桌上那杯常温水，是我特意倒好的。','去无条件支持的可见热气，不说常温水不蒸发'),('我没有急着去拿奖励，只是看着那杯已经空了一半的水，心里觉得踏实。','我看着桌边那杯水，心里觉得踏实。','不加奖励或一口半杯的未铺垫细节')],
346:[('“叮铃铃——"','“叮铃铃——”','闭引号'),('同桌小雅','同伴','只用关系称呼'),('小雅','同伴','称呼全篇一致')],
349:[('小杰','第一位同学','不用额外姓名，区分两位角色'),('李老师','老师','不用额外姓'),('小雅','另一位同学','另一人物称呼'),('在第一位同学的“大哭”旁画了个问号，又在另一位同学的“转身”旁打了个勾，却迟迟没有连成线。','分别圈出第一位同学写的“大哭”和另一位同学写的“转身”，把两份稿纸放在一起。','不以问号/勾预判两版正误；不编故事前文')],
350:[('老师说过，颜料要少放，多了容易混浊。','老师提醒，每次少量取色。','不把纯取量直接当混浊成因')],
}
assert sha(SRC.read_bytes())==EXPECTED
rows=list(map(json.loads,SRC.read_text(encoding='utf-8').splitlines()))
assert len(rows)==50 and set(N)=={r['sequence'] for r in rows}==set(range(301,351))
cache={};reviews=[];candidates=[];deferred=[]
for r in rows:
 seq=r['sequence'];j=r['job'];m=j['metadata'];raw=r['raw'];b=r['body_raw']
 assert b==raw['raw_text'] and sha(b.encode())==r['body_raw_sha256']
 assert objsha(j)==raw['job_sha256'] and objsha({'system':j['system'],'prompt':j['prompt']})==raw['input_sha256']
 for pk,hk,idk,payload in [('source_jobs_file','source_jobs_file_sha256','id',j),('source_raw_file','source_raw_file_sha256','job_id',raw)]:
  p=ROOT/r[pk]
  if str(p) not in cache:
   assert sha(p.read_bytes())==r[hk]
   cache[str(p)]={x[idk]:x for x in map(json.loads,p.read_text(encoding='utf-8').splitlines())}
  assert cache[str(p)][j['id']]==payload
 verdict,axes,reason,quotes=N[seq];assert all(q in b for q in quotes),(seq,quotes)
 editorial='deferred_reframe' if seq==344 else 'minor_revision' if seq in OPS else 'accept'
 record={'sequence':seq,'parent_document_id':m['original_work_id'],'title':m['title'],'grade':m['grade'],'genre':m['genre'],'artifact_scope':m['artifact_scope'],'grade_is_reader_target_not_character_age':True,'reviewer':'legacy_review AI independent of source card/body author; not human expert','reviewed_at':datetime.now().astimezone().isoformat(),'source_file':str(SRC.relative_to(ROOT)),'source_file_sha256':EXPECTED,'source_row_sha256':objsha(r),'source_job_sha256':objsha(j),'actual_model_input_sha256':raw['input_sha256'],'source_body_sha256':r['body_raw_sha256'],'source_job':j,'source_raw_record':raw,'body_raw':b,'source_raw_file':r['source_raw_file'],'source_raw_file_sha256':r['source_raw_file_sha256'],'source_jobs_file':r['source_jobs_file'],'source_jobs_file_sha256':r['source_jobs_file_sha256'],'complete_card_job_body_read':True,'original_content_verdict':verdict,'original_editorial_verdict':editorial,'issue_axes':axes,'format_only_is_not_content_failure':seq==312,'source_only_deviations_are_not_automatically_false_science':True,'reason':reason,'literal_evidence':[{'quote':q,'start':b.index(q),'end':b.index(q)+len(q)} for q in quotes],'source_card_full_slots_pass':False if axes or seq in (309,313,314,315,317,318,321,326,327,336,339,343,348) else None,'source_card_full_slots_pass_not_inferred_from_content_accept':True,'image_input_needed':False,'text_scenario_is_not_visual_understanding':True,'teacher_eos_not_quality_pass':True,'training_ready':False,'deployment':False,'new_independent_work_count':0}
 reviews.append(record)
 if seq==344:deferred.append(record);assert seq not in OPS
 if seq in OPS:
  cur=b;ops=[]
  for old,new,why in OPS[seq]:
   count=cur.count(old);assert count>0,(seq,old)
   oldbody=cur;cur=cur.replace(old,new)
   ops.append({'before':old,'after':new,'count':count,'reason':why,'before_body_sha256':sha(oldbody.encode()),'after_body_sha256':sha(cur.encode())})
  assert not any(t in cur for t in ['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】']) and '\r' not in cur
  candidates.append({'sequence':seq,'parent_document_id':m['original_work_id'],'title':m['title'],'grade':m['grade'],'genre':m['genre'],'artifact_scope':m['artifact_scope'],'source_card':m['content_brief'],'source_job':j,'source_job_sha256':objsha(j),'source_input_file_sha256':EXPECTED,'source_row_sha256':objsha(r),'original_body_sha256':sha(b.encode()),'body_raw_sha256':sha(cur.encode()),'original_body':b,'body_raw':cur,'operations':ops,'full_unified_diff':''.join(difflib.unified_diff(b.splitlines(keepends=True),cur.splitlines(keepends=True),fromfile='original',tofile='local-editorial-candidate')),'author':'legacy_review AI','edit_kind':'explicit bounded editorial gold; not original teacher output','original_content_verdict_preserved':verdict,'original_editorial_verdict_preserved':editorial,'issue_axes':axes,'independent_review_pass':False,'independent_fulltext_review_required':True,'source_grade_genre_scope_retained':True,'training_ready':False,'deployment':False,'new_independent_work_count':0})
def write(name,data):
 p=OUT/name
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for r in data:f.write(canon(r)+'\n')
 return {'rows':len(data),'sha256':sha(p.read_bytes())}
files={n:write(n,rs) for n,rs in [('original-reviews.actual50.jsonl',reviews),('local-edits.actual16.candidate.jsonl',candidates),('deferred.original1.jsonl',deferred)]}
assert len(candidates)==16
manifest={'input_sha256':EXPECTED,'reviewed_rows':50,'sequence_range':[301,350],'source_actual_genre_counts':dict(collections.Counter(r['job']['metadata']['genre'] for r in rows)),'original_content_counts':dict(collections.Counter(r['original_content_verdict'] for r in reviews)),'original_editorial_counts':dict(collections.Counter(r['original_editorial_verdict'] for r in reviews)),'local_candidates':16,'format_only_sequence':[312],'deferred_sequence':[344],'candidate_editor_is_not_independent_reviewer':True,'source_files_job_input_body_sha_verified':True,'files':files,'training_ready':False,'deployment':False,'new_independent_work_count':0}
with (OUT/'manifest.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(manifest,ensure_ascii=False))
