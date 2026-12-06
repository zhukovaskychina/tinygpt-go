#!/usr/bin/env python3
"""Plan private offline teacher jobs; never certify generated text or train."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from prompt_contract import TASK_LABELS

ROOT = Path(__file__).resolve().parents[1]
GENRES = ('记叙', '写人', '写景', '状物', '想象', '应用文')
BANDS = {1:(70,160),2:(110,230),3:(200,360),4:(260,450),5:(300,580),6:(350,650)}
SYSTEM = '你是小学语文离线教材编辑。创作虚构、适龄、自然具体的短文；不冒充真实学生，不写真实未成年人隐私。严格按要求输出唯一JSON对象，无代码围栏、无额外讲解。不得用套话拔高主题，不得替换人名复制同一故事。'
PLAIN_BODY_SYSTEM = '你是小学语文离线教材编辑。创作虚构、适龄、自然具体的短文；不冒充真实学生，不写真实未成年人隐私。只输出正文纯文本，可用自然换行分段；不输出JSON、标题、代码围栏或额外讲解。不得用套话拔高主题，不得替换人名复制同一故事。'
EDIT_SYSTEM = '你是离线学生原文校对员，不是创作者。只忠实修正已有文字中的轻度错字、语病、标点、人称及明确数字错误；不得新增事件、人物动机、结局或替原文编故事。严重破损或无法轻修必须明确拒绝。原稿身份与来源须保留，不因来源是数据集就默认合格。只输出所要求的JSON。'
PLAIN_EDIT_SYSTEM = '你是学生旧作文的忠实校对员，不是创作者。只改明确错别字、语病、指代、标点和引号边界，保留原人物、事件、立意与结局，不扩写，不换故事。只输出正文纯文本，不输出JSON、标题或改动说明。若无法忠实校对，单独输出“拒绝校对：具体原因”；若必须另编情节或重构，单独输出“需要重写：具体原因”。不能以校对名义创作新文。'
REVIEW_SYSTEM = '你是离线证据审查员，不是文章作者。只依据给定原文、任务和可核对事实审查；不得补写情节让候选显得正确，不默认来源或教师可靠。无法确认须说明，可以拒绝。只输出要求的JSON。'
EXTRACT_SYSTEM = '你是离线阅读教学资料提取员。只依据已给原文提取，不创作故事，不添加未写的原因、事件或结果。证据句由ID指定，不能改写成不存在的引文。只输出要求的JSON。'
SCENES = [
 ('阳台花盆','泥土干湿、漏水孔和小水壶'),('图书角','借阅卡、书签和卷起的书页'),('放学路口','斑马线、值班老师和雨伞'),('厨房餐桌','饺子皮、面粉和漏馅的饺子'),('公园小桥','水面倒影、桥洞和落叶'),
 ('教室窗边','透进来的光、窗帘和盆栽'),('家中抽屉','旧照片、信封和日期'),('操场跑道','接力棒、白线和运动鞋'),('社区菜园','豆苗、竹竿和浇水桶'),('小区门口','快递纸箱、胶带和回收桶'),
 ('早餐摊旁','蒸笼、零钱和排队的人'),('校门公告栏','失物启事、通知和图钉'),('美术教室','颜料盘、画纸和洗笔水'),('科学观察桌','种子、棉花和观察记录'),('奶奶的缝纫盒','纽扣、布头和针线'),
 ('公交车站','站牌、座位和候车队伍'),('雨后的院子','水洼、蜗牛和湿树叶'),('春天河堤','柳枝、风筝和长椅'),('夏天葡萄架','叶子、果穗和遮阳棚'),('秋天银杏路','扇形叶、清扫车和布袋'),
 ('冬天屋檐下','冰凌、积雪和脚印'),('学校食堂','餐盘、汤勺和剩饭桶'),('劳动工具室','扫帚、簸箕和摆放标记'),('音乐教室','节拍器、小鼓和乐谱'),('手工活动桌','硬纸板、圆头剪刀和模型桥'),
 ('郊外农场','玉米秆、秤和采摘篮'),('海边沙滩','贝壳、潮线和沙堡'),('山脚石阶','树荫、水壶和路标'),('老街小铺','木门、秤砣和纸包'),('夜晚窗台','月光、台灯和作业本'),
 ('周末市场','菜篮、价签和找零'),('班级展示墙','作品卡、姓名贴和留言'),('学校棋桌','棋子、计时钟和棋谱'),('家庭水槽','洗菜盆、水龙头和接水桶'),('乡间小院','鸡窝、竹篱笆和谷粒'),
 ('校园广播室','话筒、播音稿和值班表'),('家中冰箱门','便条、磁贴和购物清单'),('课间走廊','饮水机、杯架和提醒牌'),('社区活动室','旧报纸、椅子和活动签到表'),('学校小池塘','浮叶、石边和安全栏杆'),
 ('屋顶晾衣区','衣夹、床单和风'),('家中储物柜','旧玩具、收纳盒和标签'),('校园大树下','树皮、蚂蚁和树影'),('田边小水沟','流水、石块和小草'),('节日前窗边','窗花、红纸和透光图案'),
 ('班级邮筒旁','明信片、信封和投递口'),('校内义卖摊','手工书签、价目表和零钱盒'),('家中书桌','橡皮屑、铅笔和错题本'),('社区小舞台','幕布、道具和座位牌'),('校车停靠点','安全带、车牌和上车队伍')]
DEVELOPMENTS = (
 ('观察前后变化','记录两个具体细节和先后变化，结尾回到眼前的小发现'),
 ('遇到一个小困难','困难须来自物件特性，写一次失败、调整办法和实际结果'),
 ('和别人商量合作','两人意见不同，先各说理由，再分工尝试，用行动体现人物'),
 ('纠正自己的误会','先凭一个线索误判，再发现另一线索，解释怎样改正'),
 ('为下一次做准备','从一次不方便出发，整理或制作小物件，交代用途和试用结果'))
ANGLES = {
 '记叙':'写一件真实可发生的小事，起因经过结果清楚。',
 '写人':'写一位虚构熟悉的人，通过动作和两句简短对话体现一个特点，不堆外貌。',
 '写景':'写一个固定地点的景色，按观察位置或时间顺序，事情只作线索，不写成游记流水账。',
 '状物':'选择其中一个物件或植物，形态、用途或生长特点准确，通过使用或观察突出特点。',
 '想象':'只给一个物件一种幻想能力，交代能力限制与代价，解决一个小问题，明确是想象故事。',
 '应用文':'按指定用途写可实际执行的文稿，称呼、事项、时间地点与落款完整，数字一致，不伪造真实联系方式。'}
FORMS=('便条','邀请信','失物招领启事','班级活动通知','给同学的建议信','观察记录','小制作说明','值日安排','倡议书','活动小结')
EVENT_FIELDS=('participants','object_feature','goal','obstacle','evidence','action','turn','outcome','originality_note')
EVENT_LENSES=(
 '对一个现象有不同解释，用可观察线索区别，允许最后仍不能确定',
 '原先的操作顺序影响结果，查明哪一步必须在先，不一律以成功收尾',
 '两人目标不同，实际分配有限的时间或空间，交代谁放弃了什么',
 '同一材料在干湿、软硬或受力状态下表现不同，写真实而安全的观察',
 '传话或标记漏了关键条件，核对原始信息后改变一项具体决定',
 '发现旧物的新用途，同时遇到它不适合另一用途的边界',
 '发现先前的归类标准不合适，改用可解释的新标准而非只换标签',
 '预期和实际数量不一致，找到具体来源，不把所有问题都写成计算错误',
 '观察位置或时间改变可见现象，说明哪些是外观变化而非物体本身改变',
 '一次好意产生了不方便，听取对方真实需要后改做另一件具体的事',
 '出现两种都可行的方法，比较实际限制后选择，并保留尚未解决的部分',
 '原有规则在一个新情况不适用，说明由谁按什么理由修订或暂缓',
 '缺少必要物品或人员，调整目标或计划，不凭空出现万能帮助者',
 '发现记录中前后矛盾，保留原记录并重新观察，交代仍可信与不可信的部分',
 '一次意外暴露了平时未注意的用途或关系，改变后续整理或使用方式',
 '需要保护一个不易看见的细小对象，改变自己的位置或行动而非训诫别人',
 '与熟悉习惯相反的细节让人停下来核查，查明来自时机、权限或对象差异',
 '计划尚未完成但获得一个可靠的小结果，清楚记录下一步条件而非强行圆满')
CAUSE_KINDS=('材料性质','信息缺失','信息冲突','时间顺序','资源限制','目标冲突','观察条件','分类标准','职责权限','数量来源','行为副作用','环境变化')
DECISION_KINDS=('重新观察','核对原始记录','改变步骤','比较方案','协商分工','改变目标','等待条件','小范围试验','改变分类','保留不确定','请求许可','减少干扰')
OUTCOME_KINDS=('解决','部分解决','发现误解','改变计划','暂缓','保留不确定')
V4_SEEDS=(
 ('我和同桌','放学收画具','放学时蓝铅笔滚到桌脚，同桌指给我看，我捡起放回文具盒，合上盒盖后装进书包。只写这一小事，不编竞赛胜利。'),
 ('我和门卫叔叔','雨后校门','叔叔发现门边有小块积水，搬来防滑垫，扶稳快滑动的垫角，提醒走来的孩子慢慢走。用动作和一句话写他的细心，不加英雄赞歌。'),
 ('我','清晨窗外','窗外近处树叶上有亮亮水珠，中间石子路湿润，远处白色小花连成一排；晨光渐亮，树枝上有鸟叫。保持同一窗边观察顺序。'),
 ('我','旧橡皮','一块白色长方形橡皮，外套蓝纸，常用的一角已变圆；能擦铅笔字，擦过留下细小屑。我把碎屑扫进纸篓。重点写物的外形和用途。'),
 ('我和同桌','会提醒的鞋盒','明确幻想：鞋盒只能读出我预先放进去的一张便条，每天一次，读完要沉睡一天。我想记住收彩笔，写好便条后开盒听到提醒，随即把彩笔收好，盒子安静下来。只有读便条这一能力。'),
 ('我和同桌','借胶棒便条','应用文种：便条。给同桌说明明天美术课想借胶棒贴纸，自己会轻轻使用，课后擦净盖好并当面归还；若不方便可在便条背面告诉我。礼貌感谢，落款同学，虚构日期5月8日。'),
 ('我和爸爸','整理种子纸袋','纸袋装了两类不同种子但标签掉了；我原本要混装，爸爸提醒暂不确定就分开。我分别装好、保留原袋，等询问送种子的人再标名；当日只完成整理，不冒称辨出种类。'),
 ('我和奶奶','补布袋','奶奶发现布袋底角开线，先翻到里面找线头，戴上老花镜，慢慢补牢，再把袋口抚平让我试装书。我观察她认真耐心的动作，不虚构针线魔法。'),
 ('我','雨后菜园','小路颜色变深，菜叶上留着水滴，竹竿旁泥土湿润，远处屋檐滴水，太阳出来后叶面明亮。只写可看到听到的景物，不从叶色推断疾病。'),
 ('我','红色小水壶','壶身红色，弯弯的把手与短壶嘴，盖子可以拿下，盛水后比空壶重。我握住把手倾斜，水从壶嘴流向花盆边；写外形和使用感受。'),
 ('我和爷爷','会复述的木兔','明确幻想：木兔只能复述一句预先告诉它的话，说完就会失声一天，不能自己思考。我想提醒爷爷钥匙放在挂钩上，先教好它；爷爷经过时听到提醒找到钥匙，木兔安静休息。不要再给它飞行或变身能力。'),
 ('图书角小组和同学们','整理图书角通知','应用文种：通知。虚构周五下午4点在本班教室整理图书角，带一张旧报纸垫桌；先归还借书，再按书架原编号摆回，错放的书交给图书角小组核对；4点20分结束，落款小组，日期5月15日。不要改写成我参加活动的回忆。'),
 ('我和同学','纸桥试验','我们用同一张纸、相同书本间距试纸桥：平纸放三枚相同小棋子就弯下，沿折痕折成有起伏的纸桥后能暂时承住五枚。只报这次观察结果，不说所有纸桥都必然如此；收好材料，试验结束。'),
 ('我和公交司机','等老人坐稳','司机把车停稳后耐心等待拄拐的老人上车，轻声提醒扶好，看到老人坐稳才开车。写司机观察车内情况、说话语气与稳稳操作，不把让座写成魔法。'),
 ('我','秋日操场','早晨跑道边落叶颜色不一，远处旗杆影子斜铺在地上，栏杆间透进清亮的光；课前有人慢跑，脚步声由远到近。按近处到远处组织景色，不写比赛获胜。'),
 ('我','旧书签','硬纸书签顶端穿一根蓝绳，边缘磨出细毛，一面画有小桥，一面留着读书日期。夹在书页间能标记位置，取下时不用折书角。写结构、旧痕与实际用途。'),
 ('我和班长','只能补一次黄色的画笔','明确幻想：画笔每天只可把一块白纸变黄一次，使用后笔尖失去颜色直到次日。我想给班级画上的太阳补色，只选太阳那一块，一笔后变黄，画笔变回普通笔，班画完成。规则不可在末尾忽然扩大。'),
 ('班级同学们','节约纸张倡议','应用文种：倡议书。说明草稿纸常只用一面就丢弃的现象，提出先用完空白面、单面纸集中放盒、完整本子不随意撕页、废纸按班级原回收要求整理；邀请同学从本周做起，落款班级环保小组，虚构日期5月12日。'),
 ('我和同桌','重新剪纸','第一次剪纸时折边没有对齐，展开图案歪了。我检查折痕，重新对齐压平，沿画线慢慢剪；展开后几边对齐，把作品贴在展示纸上。不要说同样动作凭努力突然成功。'),
 ('我和同桌','核对借书卡','同桌整理卡片时发现两本书被抄成同一编号，先对照书脊原标签，再问借书同学确认；把记错的一张改好并保留修改痕迹。通过耐心查证写其认真，不凭感觉改号。'),
 ('我','冬天清晨小路','路旁枝条上有细白霜，低处水洼结一层薄冰，屋顶边缘泛白；阳光照来有亮点，远处传来扫路声。我沿已清扫的小路观察，不把霜雪冰混作一个现象解释。'),
 ('我','旧雨伞','深蓝伞面、弯柄、可收拢的伞骨和扣带；打开时伞面撑开，收好后用扣带固定，伞柄的磨痕来自长期使用。选一个真实结构说明用途，不写小挂钩万能防风。'),
 ('我和爷爷','记声音的石头','明确幻想：石头只记住最近听到的一句话，能回放一次，回放后要安静一天。我忘了爷爷教的绕口令，发现石头仍记着；听完复述给爷爷，学会那一句，石头安静下来。不是靠门铃判断陌生人身份。'),
 ('班长和邻班老师','种子观察展邀请','应用文种：邀请信。邀请邻班老师参加虚构5月20日下午2点本班教室的小型种子观察展，先看各组观察记录，再听两组介绍，预留提问时间；说明希望老师给记录方法建议，若有空请通过班主任回复，礼貌收尾并落款班长。'),
 ('我和组长','改正抄错的活动日期','我把活动日期抄成5月15日，组长拿原通知核对是5月18日。我承认抄错，改自己的记录，再逐一告知已转发的两位同学，收到他们确认；不宣称通知所有未联系的人。'),
 ('我和修书阿姨','整理旧书','阿姨修补班级旧书前先翻查破页，轻轻刷掉纸屑，把散页顺好，再用合适补纸修补；遇到缺页先做记录，不编内容补上。我通过细致动作和她解释的两句话认识她的认真。'),
 ('我','夏日傍晚活动场','太阳落低时场地地面从明亮变柔和，栏杆影子拉长，树叶有风声，远处孩子收起球，云边还留橙色。按光线和声音变化描写，避免无根据的宏大感悟。'),
 ('我','用了多年的木尺','木尺上有清楚刻线和数字，边角磨圆，零刻线与尺端不是同一处。我用它画直线，量物时从零刻线对齐而非凭尺端。只解释这把尺的细节，不编具体测量数字。'),
 ('我和同桌','只提醒一次雨的风铃','明确幻想：风铃每天只能提前提醒一次即将到来的雨，提醒后当天不再发声。我正把班级壁报放在院中晾干，听到提醒，与同桌先把壁报搬到屋檐下；雨落时纸仍干，风铃沉默，目标完成。不能又让它停雨。'),
 ('图书小组和同学们','图书交换活动方案','应用文种：活动方案。虚构下周三下午课后在本班教室交换书，每人带一本完整、愿意交换的书；先登记书名和原主人，再分区浏览，自愿双方确认后交换；未交换者原书带回，结束核对登记并清理桌面。列准备、流程、分工和收尾，不伪造已举行成绩。'),
 ('我和排练组长','查清排练时段','我把原通知两个组的时间看混，以为本组4点排练；到场后先不责怪别人，和组长查原通知看到本组3点、另一组4点。我们联系本组同学安排补练，并更正日程；写清承认失误、核对与补救。'),
 ('我和外公','修旧竹篮','外公先摸清篮边松动处，找颜色和宽度合适的竹篾，顺着原编织方向慢慢补；遇到不合的先取下重试，完成后轻轻试提。我主要观察他专注的动作和对旧物的珍惜，不把孩子写成掌握危险工艺的专家。'),
 ('我','雨后河堤','近处栏杆有水珠，堤边草叶伏着，河面映出断续的云影，远处小桥渐清晰；风过时水面与树影变动，沿步道由近到远描写。只写所见，不凭石头换位置就断言搬运原因。'),
 ('我','可调台灯','这盏台灯有稳底座、可弯灯颈、灯罩和三档亮度开关，底座边有使用磨痕。我调整灯颈让光落到书页，再换档比较这次看见的明暗。写部件配合与真实使用体验，不将台灯亮度与月亮自发光混同。'),
 ('我和同桌','停住影子的粉笔','明确幻想：粉笔每天只能让圈内的影子停住三分钟，真实物体照常运动，用后粉笔缩短一半。我想临摹叶影做书签，圈住投影后描完轮廓；三分钟到影子又动，粉笔剩半截，我收好完成的书签。只这一能力，不能停人和时间。'),
 ('班级同学和老师','图书角分类标签建议信','应用文种：建议信。向老师说明同类书混放、只靠颜色难查找的具体问题；建议先在一个书架试用颜色加文字标签，保留原编号，安排轮值检查归位，两周后听取借阅同学反馈再决定是否推广。区分建议和已证实效果，礼貌结尾落款班级读书小组。')
)

def dumps(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def sha(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def job_sha(job):
    """SHA256 of complete canonical job, excluding no fields (no stored self-hash)."""
    return sha(dumps(job))

def input_sha(job):
    return sha(dumps({k:job[k] for k in ('system','prompt')}))

def write_jsonl(path,rows):
    with Path(path).open('x',encoding='utf-8',newline='\n') as f:
        for row in rows:f.write(dumps(row)+'\n')

def output_contract():
    return ('输出字段：title短标题，body完整正文字符串（可用\\n分段），grade整数1到6，genre指定体裁，'
            'outline为3到5个与正文相符的短要点，material_brief为40到90字的具体素材梗概（保留人物关系、起因、关键行动与结果；不要空泛点评），'
            'qa恰好3个对象，每个含question、answer、quote；问题依赖本文的不同具体事实，答案简短，quote为正文中逐字出现且只出现一次的连续原文、足以支持该答案；'
            'edits为修改数组（新作填[]；旧文逐项含before、after、reason），reject_reason为拒绝原因（合格填空字符串）。不要输出字数尾巴，不含问答角色标签。')

def genre_contract(genre,form=None):
    return {
      '记叙':'写一件具体日常小事，起因、行动与结果清楚；不强制失败、反转、成功或道理。',
      '写人':'围绕一位明确人物的一个特点，通过具体动作、语言和细节呈现；不是只讲我做了一件事。',
      '写景':'以一个地点或景物为中心，按位置或时间次序写至少三项具体可观察细节；不要求困难、冲突、误解或解决问题。',
      '状物':'选一个明确物件或植物，写外形、结构、真实特性与用途，细节围绕它组织；不要求人物争执、误解反转或修理故事。',
      '想象':'明确是幻想故事，只设一种幻想能力，明确它的使用条件或限制和代价，前后遵守规则；不能把幻想结论说成现实科学。',
      '应用文':f'只写一份可直接使用的{form or "本题指定类型的应用文"}，有明确受众、用途与真实相容的事项。邀请需邀请事项/时间/地点；通知需具体安排；说明需材料/步骤；不填日期姓名占位符，不写成一整段回忆叙事。'
    }[genre]

def prepare_body_pilot_revision(out,source_jobs):
    """A 12-job diagnostic, body first; never recycle original failures as passes."""
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    old={j['id']:j for j in _load_rows(source_jobs)}
    wanted=('new-g1-0-000','new-g6-0-000','new-g2-1-000','new-g5-1-000',
            'new-g1-2-000','new-g4-2-000','new-g3-3-000','new-g5-3-000',
            'new-g2-4-000','new-g6-4-000','new-g3-5-000','new-g6-5-000')
    jobs=[]
    for did in wanted:
        source=old[did];meta=source['metadata'];grade=meta['grade'];genre=meta['genre'];lo,hi=BANDS[grade];target=(lo+hi)//2
        scene=meta['scene'];facts=[]
        if scene=='夜晚窗台':facts.append('月亮不自行发光，月光是反射的太阳光；不能把月亮和台灯都说成会自行发光的光源。')
        if scene=='夏天葡萄架':facts.append('葡萄叶能遮挡部分阳光；不能将叶片可遮阳的观察反改成葡萄才会遮阳。')
        if scene=='海边沙滩':facts.append('沙堡是人用沙堆砌的；海浪可以改变沙滩，不能说沙堡由海浪自动建造。')
        if scene=='阳台花盆':facts.append('盆底排水孔排出多余水分是正常用途；不能凭流水就断定花缺水，也不把长期积水当万能解决。')
        prompt=(f'为{grade}年级写一篇{genre}作品。只写标题和正文，不在本轮生成提纲、素材或阅读问答。'
                f'正文目标约{target}字，必须在{lo}至{hi}字之间（只算body含标点，不算标题/JSON键）。'
                f'生活区域：{scene}；观察素材：{dict(SCENES)[scene]}。'+genre_contract(genre,meta.get('application_form'))+
                '原先观察正确就保留，不为了情节强造误会再纠正。证据不足可明确不知道；老师或家人说过不能替代正确事实。'
                +''.join(facts)+
                '人物只用关系称呼，地点泛称，不用真实未成年人信息；虚构日期与事项自洽。语言适龄，结尾完整，不循环，不用空泛万能总结。'
                f'输出唯一JSON对象，只含title、body、grade、genre、reject_reason。grade必须精确为{grade}，genre必须逐字为“{genre}”，'
                '不允许体裁别名或子类名；JSON键不属于正文。正文可以正常分段。若不能满足事实与体裁要求则reject_reason写具体原因。')
        jobs.append(dict(id='body-v3-'+did,task='writing_body_draft',system=SYSTEM,prompt=prompt,
                         max_new_tokens={1:450,2:650,3:900,4:1150,5:1450,6:1650}[grade],temperature=source['temperature'],
                         metadata=dict(stage='candidate',pilot_only=True,plan_version=3,source_kind='synthetic',source_job_id=did,
                                       source_jobs_sha256=file_sha(source_jobs),grade=grade,genre=genre,scene=scene,
                                       application_form=meta.get('application_form'),length_band=[lo,hi],body_target=target,
                                       factual_constraints=facts,body_first=True,derivatives_deferred=True,license='project-synthetic')))
    out.mkdir(parents=True);write_jsonl(out/'jobs.body.jsonl',jobs)
    report=dict(stage='body-only-diagnostic-pilot',training_ready=False,jobs=len(jobs),genres=dict(Counter(j['metadata']['genre'] for j in jobs)),
                max_new_tokens=sum(j['max_new_tokens'] for j in jobs),source_jobs_sha256=file_sha(source_jobs),
                scope='new prompt trial only; old36 remain rejected and frozen; not a formal9000 plan',
                outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def prepare_body_grid_revision(out):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    assert len(V4_SEEDS)==36
    jobs=[]
    for index,(participants,scene,brief) in enumerate(V4_SEEDS):
        grade=index//6+1;genre=GENRES[index%6];lo,hi=BANDS[grade]
        form=brief.split('应用文种：',1)[1].split('。',1)[0] if genre=='应用文' else None
        count,per={1:(1,100),2:(1,160),3:(3,75),4:(4,80),5:(5,85),6:(5,100)}[grade]
        structure=(f'正文一个自然段，约{5 if grade==1 else 8}句，每句约20字。' if grade<=2 else
                   f'正文主体{count}个自然段，每段目标约{per}字，每段必须增加本题实际观察、行动、对话或具体安排，不重复上一段。')
        prompt=(f'为{grade}年级写一篇{genre}作品。人物固定为：{participants}；只用这些关系称呼，不得新增姓名。'
                f'主题：{scene}。本篇独立具体内容：{brief}。'+genre_contract(genre,form)+
                structure+f'正文合计目标约{count*per}字，硬范围{lo}至{hi}字（含标点，仅正文，不算标题JSON键）。'
                '应用文的称呼与落款可额外单独成短段，主体仍须有具体内容；收尾匹配本题指定文种。'
                '幻想写一个明确小目标，至少完成一次实际尝试并以成功、失败或主动放弃收束，不停在无穷的谜题。'
                '原先判断正确就保留，不强行反转科学事实；不知道的原因不捏造。段落不足时补具体事实而非万能结尾。'
                f'输出唯一JSON：{{title,paragraphs:[正文自然段字符串],grade:{grade},genre:"{genre}",reject_reason:""}}。'
                '不另写body，不含提纲素材QA。paragraphs每项就是正常一段，不把换行写成字符反斜杠n；称呼日期也不得用占位符。')
        jobs.append(dict(id=f'body-v4-g{grade}-{index%6}',task='writing_body_draft',system=SYSTEM,prompt=prompt,
                         max_new_tokens={1:500,2:700,3:1000,4:1400,5:1700,6:2000}[grade],temperature=.8,
                         metadata=dict(stage='candidate',plan_version=4,pilot_only=True,source_kind='synthetic',grade=grade,genre=genre,
                                       scene=scene,content_brief=brief,participants=participants,length_band=[lo,hi],
                                       application_form=form,
                                       target_paragraphs=count,target_characters_per_paragraph=per,target_body_characters=count*per,
                                       paragraphs_output=True,allow_extra_application_short_paragraphs=genre=='应用文',
                                       scope='36 real-content planning briefs, one per cell; not 360 or9000 finished works',license='project-synthetic')))
    out.mkdir(parents=True);write_jsonl(out/'jobs.body.jsonl',jobs)
    report=dict(stage='body-grid-diagnostic-pilot',training_ready=False,jobs=36,cells=36,planned_briefs=36,finished_works=0,
                max_new_tokens=sum(j['max_new_tokens'] for j in jobs),automatic_expansion=False,
                outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def prepare_legacy_body_pilot(out,bnu_path,legacy_path,selection_path):
    """Only selected deidentified20 are uploaded; source grades never inferred."""
    import re
    from collections import defaultdict
    from build_elementary_comprehensive import clean_essay_footer
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    bnu=_load_rows(bnu_path);legacy=_load_rows(legacy_path);selected=_load_rows(selection_path)
    lookup=defaultdict(list)
    for i,row in enumerate(bnu):lookup[clean_essay_footer(re.sub(r'\s+','',row['content']))[0]].append(i)
    mappings=[];by_id={row['document_id']:row for row in legacy}
    for row in legacy:
        matches=lookup.get(row['original_body'],[]);grades={bnu[i].get('grade') for i in matches}
        verified=len(grades)==1 and next(iter(grades),'unknown') in ('G01','G02','G03','G04','G05')
        mappings.append(dict(legacy_id=row['document_id'],legacy_body_sha256=row['original_body_sha256'],bnu_raw_indices=matches,
                             source_grade=next(iter(grades)) if len(grades)==1 else 'unknown',grade_verified_from_source=verified,
                             unknown_preserved=not verified,matching='exact body after owning legacy footer/whitespace transform'))
    jobs=[];sources=[]
    for item in selected:
        old=by_id[item['legacy_id']];index=item['raw_index'];source=bnu[index]
        assert clean_essay_footer(re.sub(r'\s+','',source['content']))[0]==old['original_body']
        assert source['grade']==item['source_grade']
        title=source['title'];text=old['original_body'];deid=[]
        for before,after in (('林楠','那位同学'),('小明','孩子'),('五年三班','某班'),('华阳街的大道','附近的一条路')):
            if before in text or before in title:
                deid.append(dict(before=before,after=after,reason='remove potentially identifying student name/class or specific street before private GPU upload'))
                text=text.replace(before,after);title=title.replace(before,after)
        if re.search(r'1[3-9]\d{9}|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|[\u4e00-\u9fff]{3,}(?:小学|中学)',text):raise ValueError('local privacy check needs review')
        # Fictional animal names and openly fictional story roles are not student identity fields.
        sid='oldbody-'+old['document_id']
        sources.append(dict(document_id=sid,legacy_id=old['document_id'],legacy_source_row_sha256=old['source_row_sha256'],
                            original_instruction=old['original_row']['messages'][0]['content'],original_title=source['title'],
                            original_legacy_body=old['original_body'],original_legacy_body_sha256=old['original_body_sha256'],
                            bnu_raw_index=index,bnu_raw_row=source,bnu_raw_row_sha256=sha(dumps(source)),
                            source_grade=source['grade'],grade_verified_from_source=True,
                            teacher_title=title,teacher_body=text,teacher_body_sha256=sha(text),deidentification=deid,
                            license='BNU teaching/research only; source attribution required',
                            attribution='北京师范大学未来教育高精尖中心“基础教育跨越式发展创新试验研究”项目',
                            local_only_do_not_upload_originals=True))
        prompt=('逐篇校对一篇真实学生旧作文，只做轻度错字、病句、标点、人称和明确数字错误的修正。'
                '原题与正文脱节、重要情节缺失、严重因果混乱、不适小学、无法确认的事实，应拒绝，不编造新故事救活。'
                '保持原事件、人物关系、叙述意图与体裁，不延长到固定字数，不因来自数据集而默认合格。'
                '原来源年级为'+source['grade']+'，这不是按字数猜的，不能改年级；本轮不需返回年级或体裁。'
                '若题名只有数字或无法判断原题，拒绝题文无法核对，不自行改题救文。童话允许拟人，不能把不可能的现实科学包装为正确知识。'
                '已作初步匿名化，只保留关系称呼/代称，不恢复或猜测真实姓名、学校、住址。'
                '输出唯一JSON {title,paragraphs:[完整校对正文段落],edits:[{before,after,reason}],reject_reason}。'
                '合格则reject_reason空串，未改可edits空数组；拒绝时paragraphs可空，reject_reason必须具体。'
                '逐项before必须来自原文，after必须出现在修订正文，删除可为空串；不能用一条重写全篇替代轻度校对。'
                '不要提纲、素材、QA，教学派生在质量复核后进行。原题：'+title+'\n原文：'+text)
        jobs.append(dict(id=sid,task='writing_edit_body',system=EDIT_SYSTEM,prompt=prompt,max_new_tokens=2400,temperature=.1,
                         metadata=dict(stage='candidate',pilot_only=True,source_kind='legacy-student-research',legacy_id=old['document_id'],
                                       bnu_raw_index=index,bnu_raw_row_sha256=sha(dumps(source)),source_grade=source['grade'],
                                       grade_verified_from_source=True,teacher_body_sha256=sha(text),
                                       source_license='BNU teaching/research only; attribution required',
                                       private_gpu_only=True,derivatives_deferred=True)))
    out.mkdir(parents=True);write_jsonl(out/'jobs.upload.jsonl',jobs);write_jsonl(out/'sources.local-only.jsonl',sources)
    write_jsonl(out/'legacy1939-grade-map.local-only.jsonl',mappings)
    report=dict(stage='legacy-body-edit-pilot',training_ready=False,jobs=len(jobs),source_grades=dict(Counter(s['source_grade'] for s in sources)),
                mapping_total=len(mappings),grade_verified=sum(m['grade_verified_from_source'] for m in mappings),
                unknown_source_grade_count=sum(m['unknown_preserved'] for m in mappings),max_new_tokens=sum(j['max_new_tokens'] for j in jobs),
                privacy_scope='Only jobs.upload.jsonl goes to existing authorized private GPU; all raw source files stay local. AI local check, not expert privacy certification.',
                inputs={str(path):file_sha(path) for path in (bnu_path,legacy_path,selection_path)},
                outputs={path.name:file_sha(path) for path in out.iterdir() if path.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def prepare_bounded_body_batch(out,cards_path,scope_policy):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    policy=json.loads(Path(scope_policy).read_text(encoding='utf-8'))
    if policy.get('proposal_only') is not False:raise ValueError('selected scope policy required')
    cards=[line.split('\t') for line in Path(cards_path).read_text(encoding='utf-8').splitlines() if line.strip()]
    if len(cards)!=300 or any(len(row)!=3 for row in cards):raise ValueError('expected300 actual three-field content cards')
    if len({row[2] for row in cards})!=300:raise ValueError('duplicate content card')
    counters=Counter();jobs=[]
    for genre,title,brief in cards:
        serial=counters[genre];counters[genre]+=1
        size=9 if genre=='应用文' else (1 if genre=='想象' else 10);grade=serial//size+1
        if grade not in range(1,7):raise ValueError('grade allocation overflow')
        low,high=policy['guidance'][str(grade)][genre]
        form=title.split('·',1)[0] if genre=='应用文' else None
        # Parent/child roles are context, not arbitrary named identities.
        intended=('完整实用文书' if genre=='应用文' else ('完整幻想小故事' if genre=='想象' else
                  policy['artifact_scopes'][0] if grade<=2 else '完整叙事/描写习作'))
        count=1 if grade<=2 else (3 if grade==3 else 4 if grade==4 else 5)
        length_note=(f'篇幅可参考{low}至{high}字；这是教学scope指导，不用无关内容灌水。'
                     '低年级写话自然简短，文书首先把事项与合适收尾写全；中高年级写成有细节、起承收束的完整作品，不能只复述素材提纲。')
        prompt=(f'请为小学{grade}年级创作一篇{genre}作品，主题为“{title}”。'
                '下面是一条本篇独有的文字情境，不是图片输入：'+brief+'。'+genre_contract(genre,form)+length_note+
                f'可用约{count}个自然段组织具体细节，段数不是为了凑格式；段落各有内容，不复述上一段。'
                '叙述者是小学生，我或我们只能指学生；写人时明确谁说谁做，不能把学生写成教育孩子的成年人。'
                '使用文字情境中的关系称呼，不必另起姓名，不写真实未成年人信息。保留给定正确事实，不为误解反转制造伪科学。'
                '不要求每篇失败后成功，不在结尾空喊伟大道理。幻想只写本次明确目标的一次使用，收束后不加第二次测试。'
                '只输出唯一JSON {title,paragraphs:[正文自然段字符串],reject_reason}。不输出年级、体裁、提纲、素材、QA或字数尾巴。'
                '如果确实无法写得适龄、因果清楚或完整，reject_reason说明具体问题，不能用占位符交差。')
        identifier=f'body-v5-{GENRES.index(genre)}-{serial:03}'
        jobs.append(dict(id=identifier,task='writing_body_draft',system=SYSTEM,prompt=prompt,
                         max_new_tokens={1:500,2:700,3:1000,4:1300,5:1550,6:1700}[grade],temperature=.7,
                         metadata=dict(stage='candidate',source_kind='synthetic',plan_version=5,bounded_batch=True,
                         source_card_id=identifier,source_card_sha256=sha(dumps([genre,title,brief])),content_brief=brief,
                         original_work_id=identifier,grade=grade,grade_basis='synthetic-target',genre=genre,scene=title,
                         application_form=form,intended_artifact_scope=intended,scope_policy_sha256=file_sha(scope_policy),
                         paragraphs_output=True,target_paragraphs=count,paragraph_count_is_advisory=True,
                         allow_extra_application_short_paragraphs=genre=='应用文',return_grade_genre=False,
                         length_is_guidance=True,length_band=[low,high],teacher_generation_is_not_quality_pass=True,
                         license='project-synthetic',student_training_performed=False)))
    out.mkdir(parents=True);write_jsonl(out/'jobs.body.jsonl',jobs)
    write_jsonl(out/'cards.frozen.jsonl',[dict(source_card_id=j['id'],grade=j['metadata']['grade'],genre=j['metadata']['genre'],
                 title=cards[i][1],brief=cards[i][2],sha256=j['metadata']['source_card_sha256']) for i,j in enumerate(jobs)])
    report=dict(stage='bounded300-body-generation-candidate',training_ready=False,jobs=300,actual_finished_works=0,
                types=dict(counters),grades=dict(Counter(j['metadata']['grade'] for j in jobs)),
                max_new_tokens=sum(j['max_new_tokens'] for j in jobs),automatic_expansion=False,
                planning_is_not_independence_proof=True,
                required_next='Actual prose, facts/causality/roles/closure review; cluster with prior selected works; teacher plus independent stratified full reading. Never promote300 to6000 automatically.',
                inputs={str(path):file_sha(path) for path in (cards_path,scope_policy)},
                outputs={path.name:file_sha(path) for path in out.iterdir() if path.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def validate_teacher_job_contract(job):
    fmt=job.get('metadata',{}).get('output_format')
    if fmt=='plain_body':
        if '只输出正文纯文本' not in job['system'] or '唯一JSON' in job['system'] or '只输出正文纯文本' not in job['prompt']:
            raise ValueError('whole-job plain-body system/prompt contract conflict')
    if job.get('task') in ('writing_edit','writing_edit_body') and '创作虚构' in job['system']:
        raise ValueError('editor job inherits creative system')


def prepare_plain_body_cards(out,cards_path,scope_policy,temperature=.7):
    """Freeze reviewed concrete cards; only this new revision uses plain prose."""
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    if not 0<=temperature<=1:raise ValueError('temperature must be between0 and1')
    cards=_load_rows(cards_path);policy=json.loads(Path(scope_policy).read_text(encoding='utf-8'))
    if policy.get('proposal_only') is not False:raise ValueError('selected scope required')
    if not cards or len({c['id'] for c in cards})!=len(cards):raise ValueError('empty/duplicate card IDs')
    if len({c['content_brief'] for c in cards})!=len(cards):raise ValueError('duplicate content briefs')
    jobs=[]
    for card in cards:
        grade=card['grade'];genre=card['genre'];title=card['title']
        if type(grade) is not int or grade not in range(1,7) or genre not in GENRES:raise ValueError('invalid card grade/genre')
        low,high=policy['guidance'][str(grade)][genre]
        prompt=(f'为小学{grade}年级创作一篇完整的{genre}作品，题目为《{title}》。'
                '这是文字情境，不是图片输入：'+card['content_brief']+'。'
                '必须保持的事实与角色约束：'+card['fact_role_constraints']+'。'
                '文章推进与收束：'+card['closure_or_observation_structure']+'。'+genre_contract(genre,None)+
                f'篇幅参考{low}至{high}字，正文应有具体细节与自然收尾；长度是指导，不灌无关道理凑数。'
                '按本篇内容用自然段组织，每段推进不同内容，避免长逗号串和全称重复。'
                '不要套每篇先误解再反转、获表扬、万能成长的固定结构。用关系称呼，无需另起姓名。'
                '只输出正文纯文本，可以自然换行分段；不重复标题，不输出JSON、代码块、字数、年级、体裁、提纲、QA、解释或任务标签。')
        identifier=card['id'].replace('card','plain')
        jobs.append(dict(id=identifier,task='writing_body_draft',system=PLAIN_BODY_SYSTEM,prompt=prompt,max_new_tokens={1:500,2:700,3:1000,4:1300,5:1550,6:1700}[grade],temperature=temperature,
                         metadata=dict(stage='candidate',source_kind='synthetic',plan_version=6,output_format='plain_body',
                         title=title,grade=grade,grade_basis='synthetic-target',genre=genre,scene=title,content_brief=card['content_brief'],
                         source_card_id=card['id'],source_card_sha256=sha(dumps(card)),original_work_id=identifier,
                         scope_policy_sha256=file_sha(scope_policy),paragraphs_output=True,return_grade_genre=False,
                         target_paragraphs=1,paragraph_count_is_advisory=True,length_is_guidance=True,length_band=[low,high],
                         raw_paragraphs_preserved=True,go_export_single_paragraph=True,teacher_generation_is_not_quality_pass=True,
                         license='project-synthetic',student_training_performed=False)))
    for job in jobs:validate_teacher_job_contract(job)
    out.mkdir(parents=True);write_jsonl(out/'jobs.body.jsonl',jobs);write_jsonl(out/'cards.frozen.jsonl',cards)
    report=dict(stage='plain-body-bounded-pilot-not-full1000',training_ready=False,jobs=len(jobs),actual_finished_works=0,
                output_format='plain_body',worker_protocol_unchanged=True,max_new_tokens=sum(j['max_new_tokens'] for j in jobs),
                old_json_outputs_not_reinterpreted=True,planning_is_not_independence_proof=True,
                inputs={str(p):file_sha(p) for p in (cards_path,scope_policy)},outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report


def prepare_reading_fiction_boundary(source_jobs_path,out):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    jobs=_load_rows(source_jobs_path);changes=[]
    note=('若涉及所读作品，请使用无真实书名的原创虚构故事或诗歌片段，正文明确写“一个故事”“一首小诗”等；'
          '不得假托真实作品名、作者、章节或名句，不把自己编的片段冒充真实书中事实。读书感受依据本文给出的具体虚构片段。')
    for job in jobs:
        meta=job['metadata'];text=meta.get('content_brief','')+meta.get('title','')
        if not any(k in text for k in ('读','故事','诗','书评','主人公')):continue
        before=job['prompt'];job['prompt']=before+note
        changes.append(dict(job_id=job['id'],before_prompt=before,after_prompt=job['prompt'],reason='Bound invented reading material as explicitly fictional; source card and all other job fields unchanged.'))
    for job in jobs:validate_teacher_job_contract(job)
    out.mkdir(parents=True);write_jsonl(out/'jobs.body.jsonl',jobs);write_jsonl(out/'prompt-boundary-changes.jsonl',changes)
    report=dict(stage='reading-fiction-boundary-candidate',training_ready=False,jobs=len(jobs),changed_prompts=len(changes),
                changed_field_only='prompt for reading-related cards; no title/grade/genre/system/temperature/cap/metadata change',
                input_jobs_sha256=file_sha(source_jobs_path),outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report


def legacy_title_is_meaningful(title):
    import re
    value=title.strip()
    if not value or value in ('无题','（字）','(字)','作文','习作','文章'):return False
    if re.fullmatch(r'[\d\s（）()【】\[\]字数:：.、-]+',value):return False
    if re.fullmatch(r'(?:作文|习作|文章)\s*\d+',value):return False
    return bool(re.search(r'[\u4e00-\u9fffA-Za-z]',value))


def legacy_plain_editor_job(source):
    title=source['teacher_title'];unknown=source.get('original_title_unknown',False)
    title_note=('原题未能确认。本轮只校对正文，不因缺题拒绝，也不自行加新题；后续另据已审正文拟题并注明。' if unknown else
                '参考原题：'+title+'。原题仅作核对，不据标题补写原文没有的事件。')
    prompt=('请忠实校对下面这一篇学生旧作文。保留同一人物是谁、谁说谁做、物品归谁、事件顺序、已有数字、原意和结局。'
            '仅订正能从原文确定的错别字、语病、指代与引号/说话边界；明显笔误的数字只有上下文能唯一确定时才改。'
            '不能删后半篇换主题，不能补新动机、转折、受表扬或团圆结尾，不能给缺失情节编一个好结局。'
            '原文没有的科学结论和真实书籍引文不能补造；反派台词不等于作者观点，明确童话拟人和文学比喻不机械当现实事实错。'
            '严重因果断裂、角色无法确认、关键事实无法忠实修复或不适合小学金标时，可以拒绝。'
            '只输出正文纯文本，按需要保留自然段；不要题目、JSON、改动清单、年级体裁、提纲、QA、字数尾巴或讲解。'
            '无法忠实校对则只输出一行“拒绝校对：具体原因”；需要另编情节或重构则只输出一行“需要重写：具体原因”，不要伪作合格正文。'
            '来源年级为'+source['source_grade']+'，保持来源，不按字数猜新年级。'+title_note+'\n原文：\n'+source['teacher_body'])
    length=len(source['teacher_body']);cap=900 if length<=280 else 1800 if length<=600 else 2700
    job=dict(id=source['document_id'],task='writing_edit_body',system=PLAIN_EDIT_SYSTEM,prompt=prompt,max_new_tokens=cap,temperature=0,
             metadata=dict(stage='candidate',protocol='legacy-body-plain-v3',output_format='plain_body',
             source_kind='legacy-student-research',legacy_id=source['legacy_id'],original_work_id=source['legacy_id'],
             source_grade=source['source_grade'],grade_verified_from_source=source['grade_verified_from_source'],
             teacher_body_sha256=sha(source['teacher_body']),title=title,original_title_unknown=unknown,
             query_regenerated_required=unknown,title_not_a_gold_training_query=True,
             source_license='BNU teaching/research only; source attribution required',
             source_attribution='北京师范大学未来教育高精尖中心“基础教育跨越式发展创新试验研究”项目',
             private_gpu_only=True,original_author_school_metadata_not_uploaded=True,
             plain_rejection_prefixes=['拒绝校对：','需要重写：'],derivatives_deferred=True,
             changes_computed_offline_not_teacher_self_report=True))
    validate_teacher_job_contract(job);return job


def legacy_upload_block_reasons(title,body,forbidden):
    import re
    text=title+'\n'+body;reasons=[]
    if any(name in text for name in forbidden):reasons.append('heldout_name_anywhere')
    if any(label in text for label in TASK_LABELS):reasons.append('task_marker_anywhere')
    patterns={
        'contact_or_identifier':r'1[3-9]\d{9}|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\d{15,18}|(?:电话|手机|学号|邮编)\s*[:：]\s*\S+',
        'explicit_identity_or_byline':r'(?:我叫|我名叫|我的名字叫|姓名[:：]|作者[:：]|学校[:：])',
        'school_or_ambiguous_institution':r'[\u4e00-\u9fff]{2,16}(?:小学|中学)(?!生|科)|[\u4e00-\u9fff]{2,12}学校',
        'class_identifier':r'[一二三四五六七八九十\d]{1,3}年级?[一二三四五六七八九十\d]{1,3}班',
        'street_number':r'[\u4e00-\u9fff]{2,16}(?:街|路|巷)\d+(?:号|弄)|\d+号楼\d*单元'}
    for key,pattern in patterns.items():
        if re.search(pattern,text):reasons.append(key)
    return reasons


def prepare_legacy_plain_batch(out,bnu_path,legacy_path,map_path,excluded_sources_path,forbidden_path,count=200):
    """Freeze a bounded, metadata-minimized source batch, not corrected gold."""
    import re
    from build_elementary_comprehensive import clean_essay_footer
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    if count<10 or count%5:raise ValueError('count must be at least10 and divisible by5')
    bnu=_load_rows(bnu_path);legacy={d['document_id']:d for d in _load_rows(legacy_path)};mappings=_load_rows(map_path)
    excluded={d['legacy_id'] for d in _load_rows(excluded_sources_path)};forbidden=json.loads(Path(forbidden_path).read_text(encoding='utf-8'))
    groups={g:[] for g in ('G01','G02','G03','G04','G05')};held=[]
    for mapping in mappings:
        did=mapping['legacy_id'];old=legacy[did];grade=mapping['source_grade']
        if did in excluded:held.append(dict(legacy_id=did,reasons=['prior20_pilot_excluded_to_increase_source_coverage']));continue
        if not mapping['grade_verified_from_source'] or grade not in groups:
            held.append(dict(legacy_id=did,reasons=['unknown_grade_preserved_not_guessed']));continue
        idx=mapping['bnu_raw_indices'][0];raw=bnu[idx]
        if raw['grade']!=grade or clean_essay_footer(re.sub(r'\s+','',raw['content']))[0]!=old['original_body']:raise ValueError('owning BNU source mapping changed')
        reasons=legacy_upload_block_reasons(raw['title'],old['original_body'],forbidden)
        if reasons:
            held.append(dict(legacy_id=did,reasons=reasons,local_only=True));continue
        groups[grade].append((old['original_body_sha256'],old,raw,idx))
    per=count//5;selected=[]
    for grade,values in groups.items():
        # Deterministic content-SHA selection within length terciles, not quality cherry-picking.
        values.sort(key=lambda x:(len(x[1]['original_body']),x[0]));bands=[values[i*len(values)//3:(i+1)*len(values)//3] for i in range(3)]
        chosen=[]
        for i,band in enumerate(bands):
            n=per//3+(i<per%3);chosen.extend(sorted(band,key=lambda x:x[0])[:n])
        if len(chosen)!=per:raise ValueError('insufficient metadata-minimized sources for '+grade)
        selected.extend((grade,item) for item in chosen)
    # Preview starts with two actual full sources per verified grade.
    first=[];rest=[]
    for grade in groups:
        candidates=[x for x in selected if x[0]==grade];first.extend((candidates[0],candidates[-1]));rest.extend(candidates[1:-1])
    selected=first+rest;sources=[];jobs=[]
    for grade,(_,old,raw,idx) in selected:
        meaningful=legacy_title_is_meaningful(raw['title'])
        source=dict(document_id='legacyplain-'+old['document_id'],legacy_id=old['document_id'],source_grade=grade,
                    grade_verified_from_source=True,original_title=raw['title'],original_title_unknown=not meaningful,
                    teacher_title=raw['title'] if meaningful else '',teacher_body=old['original_body'],teacher_body_sha256=sha(old['original_body']),
                    original_legacy_body=old['original_body'],original_legacy_body_sha256=old['original_body_sha256'],
                    legacy_source_row_sha256=old['source_row_sha256'],bnu_raw_index=idx,bnu_raw_row=raw,bnu_raw_row_sha256=sha(dumps(raw)),
                    deidentification=[],privacy_gate='No author/school source metadata is in job; matching body identity/contact/institution/class patterns held local, no invented name substitutions.',
                    license='BNU teaching/research only; source attribution required',
                    attribution='北京师范大学未来教育高精尖中心“基础教育跨越式发展创新试验研究”项目',
                    local_only_do_not_upload_originals=True)
        job=legacy_plain_editor_job(source)
        if any(n in dumps(job) for n in forbidden) or any(t in dumps(job) for t in TASK_LABELS):raise ValueError('upload text leakage')
        sources.append(source);jobs.append(job)
    if len({s['original_legacy_body_sha256'] for s in sources})!=count:raise ValueError('duplicate original source bodies')
    out.mkdir(parents=True);write_jsonl(out/'jobs.upload.jsonl',jobs);write_jsonl(out/'sources.local-only.jsonl',sources)
    write_jsonl(out/'preview-first10.full.local-only.jsonl',sources[:10]);write_jsonl(out/'held-local.source-selection.jsonl',held)
    report=dict(stage='legacy200-plain-edit-candidate-not-gold',training_ready=False,deployment=False,jobs=len(jobs),
                distinct_original_body_sha256_count=count,semantic_originality_review_pending=True,
                source_grades=dict(Counter(s['source_grade'] for s in sources)),
                original_title_unknown=sum(s['original_title_unknown'] for s in sources),
                cap_levels=dict(Counter(j['max_new_tokens'] for j in jobs)),total_max_new_tokens=sum(j['max_new_tokens'] for j in jobs),
                held_local_reasons=dict(Counter(r for x in held for r in x['reasons'])),
                privacy_note='Only jobs.upload.jsonl to authorized private GPU. All BNU raw rows/source strings and local previews stay local. Pattern screening is not human/expert certification.',
                selection='40 per verified grade for200, length-tercile stratified deterministic body-SHA selection, excludes previous20; no quality pass inferred',
                student_originals_unchanged=True,source_names_events_endings_not_renamed_or_rewritten=True,
                required_next='Root full first10 preview and fixed teacher quality control, actual outputs, exact source diff and independent full review before training.',
                inputs={str(p):file_sha(p) for p in (bnu_path,legacy_path,map_path,excluded_sources_path,forbidden_path)},
                outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report


def prepare_legacy_editor_retry(out,sources_path):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    sources={s['document_id']:s for s in _load_rows(sources_path)}
    selected=('oldbody-legacy-0204','oldbody-legacy-0277','oldbody-legacy-0481','oldbody-legacy-1698','oldbody-legacy-0999')
    jobs=[]
    for did in selected:
        source=sources[did]
        prompt=('只校对以下给定学生正文，不承担新创作。先判断能否用轻度字词/标点/人称/明显数字纠正使原故事自洽。'
                '若关键事件缺失、严重因果冲突或需要另编结局才能成立，决定reject并说明；不能为了不拒绝而加新故事。'
                '童话拟人和合理夸张可以保留，不能机械当真实动物知识错误；但故事内部角色、时序和行为效果仍须相容。'
                '必须保原立意与关键段落，不删后半篇改主题，不补新团圆/受表扬结尾；不要把遗憾已买票的钱改成钱不够等另一件事。'
                '来源标题仅作参考，可能是文件编号，不用它代替正文质量判断；标题缺失者以后另标新拟教学题，不能谎称原题已经通过。'
                '输出唯一JSON {decision:"light_edit"或"reject",paragraphs:[完整修订正文段落],reason:简短具体原因}。'
                '不返回title、edits、grade、genre；完整字符diff将离线计算，自己不要编before/after。拒绝时paragraphs可空。'
                '原来源年级'+source['source_grade']+'，保持来源不变，不按字数推断。来源参考题：'+source['teacher_title']+
                '\n匿名化正文：'+source['teacher_body'])
        jobs.append(dict(id='edit-v2-'+did,task='writing_edit_body',system=EDIT_SYSTEM,prompt=prompt,max_new_tokens=2400,temperature=.1,
                         metadata=dict(stage='candidate',diagnostic_retry=True,protocol='legacy-body-simple-v2',
                         source_editor_job_id=did,legacy_id=source['legacy_id'],source_grade=source['source_grade'],
                         grade_verified_from_source=True,teacher_body_sha256=source['teacher_body_sha256'],
                         original_work_id=source['legacy_id'],private_gpu_only=True,source_kind='legacy-student-research',
                         source_license=source['license'],originals_stay_local=True)))
    out.mkdir(parents=True);write_jsonl(out/'jobs.upload.jsonl',jobs)
    report=dict(stage='corrected-editor-system-diagnostic',training_ready=False,jobs=5,max_new_tokens=12000,
                changes=['editing-only system replaces conflicting creative system','simple decision/body/reason instead of self-reported edit lists','unknown source title is not a body-quality verdict'],
                interpretation='Combined workflow correction, not a single-variable causal claim; old20 raw and failures preserved.',
                input_source_sha256=file_sha(sources_path),outputs={q.name:file_sha(q) for q in out.iterdir() if q.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def plan_new(per_cell=250,forbidden=()):
    if not 1<=per_cell<=250:raise ValueError('per_cell must be 1..250')
    jobs=[]
    for grade in range(1,7):
        for gi,genre in enumerate(GENRES):
            for index in range(per_cell):
                # A permutation changes scene/development pairing between cells.
                si=(index*17+grade*7+gi*11)%50
                di=((index//50)+grade+gi)%5
                place,objects=SCENES[si]; arc,rule=DEVELOPMENTS[di]
                form=FORMS[(index+grade+gi)%len(FORMS)] if genre=='应用文' else None
                low,high=BANDS[grade]
                viewpoint=('第一人称亲历','第三人称旁观','第一人称观察记录')[(index+gi)%3]
                prompt=(f'请为{grade}年级创作一篇{genre}短文，正文{low}至{high}字（含标点）。'
                        f'场景：{place}；可用的实物线索：{objects}。情节任务：{arc}；{rule}。'
                        f'视角：{viewpoint}。{ANGLES[genre]}'+(f'应用形式：{form}。' if form else '')+
                        ('一二年级以短句和儿童日常经验写话，不写复杂社会议论。' if grade<=2 else '语气符合小学生，具体细节推动内容，不空喊道理。')+
                        '人物只用我、同学、家人、老师等关系称呼，不使用姓名；地点为泛称。不要神化人物，不用万能结尾。'+output_contract())
                jobs.append(dict(id=f'new-g{grade}-{gi}-{index:03}',task='writing_generate',system=SYSTEM,prompt=prompt,
                                 max_new_tokens={1:900,2:1100,3:1400,4:1600,5:1900,6:2100}[grade],temperature=0.8,
                                 metadata=dict(stage='candidate',source_kind='synthetic',grade=grade,genre=genre,
                                               scenario_id=f's{si}-d{di}-g{grade}-{gi}',scene=place,development=arc,
                                               viewpoint=viewpoint,application_form=form,length_band=[low,high],
                                               forbidden_entities_sha256=sha(dumps(list(forbidden))),license='project-synthetic')))
    return jobs

def plan_event_jobs():
    """900 event-planning batches, not 9000 pre-certified concrete story seeds.

    Every final essay slot needs a generated causal chain and neighbor review.
    The old 250 scene/arc Cartesian plan must not be used as the formal corpus.
    """
    jobs=[];cell_counts=Counter()
    for batch in range(900):
        scene,objects=SCENES[batch%50];lens=EVENT_LENSES[batch//50];slots=[]
        for offset in range(10):
            cell=((batch*10+offset)*17)%36;grade=cell//6+1;genre=GENRES[cell%6]
            serial=cell_counts[cell];cell_counts[cell]+=1
            slots.append(dict(id=f'v2-g{grade}-{cell%6}-{serial:03}',grade=grade,genre=genre))
        prompt=('先只规划十个不同的具体作品事件，不写正文。每个槽位必须有独立可发生的事件链，不是同一故事改年级、体裁、人称或道具名称。'
                f'共同生活区域：{scene}；可以观察但不必都用的实物：{objects}。本批关注：{lens}。'
                '每个事件都写明：participants参与者关系；object_feature实际起作用的物件特性；goal具体目标；obstacle真正阻碍；'
                'evidence儿童能亲眼观察或核对的线索；action采取的具体行动；turn该行动为何改变原先判断或步骤；outcome具体结果；'
                'originality_note与本批其余事件的关键因果差别。以上每字段约8至35字，复杂事件可至60字。'
                '另选cause_kind、decision_kind、outcome_kind。人物只用关系称呼，不使用姓名、学校名、地址、电话。'
                '不要十篇全是弄坏物品后请老师修好，不强迫每篇有危机或教训，不预设万能解决方案。'
                '一二年级只含一条简单原因和一次儿童可理解行动；写景/状物围绕观察发现，不硬写成修理故事；'
                '应用文要有具体用途、需要传达的事实与受众；想象只允许一个清楚的幻想设定及限制，不能把虚构当科学。'
                '任何无法安排为自然适龄作品的槽位必须明确拒绝，不硬拼。'
                '输出唯一JSON {events:[{id,participants,object_feature,goal,obstacle,evidence,action,turn,outcome,originality_note,cause_kind,decision_kind,outcome_kind}],'
                'rejected:[{id,reason}]}；每个槽位恰好出现在events或rejected一次。'
                'cause_kind可选：'+dumps(CAUSE_KINDS)+'；decision_kind可选：'+dumps(DECISION_KINDS)+'；outcome_kind可选：'+dumps(OUTCOME_KINDS)+
                '。具体槽位：'+dumps(slots))
        jobs.append(dict(id=f'event-plan-{batch:03}',task='writing_event_plan',system=SYSTEM,prompt=prompt,
                         max_new_tokens=5000,temperature=.8,metadata=dict(stage='candidate',plan_version=2,
                         scene=scene,scene_features=objects,planning_lens=lens,slots=slots,
                         concrete_events_verified=False,license='project-synthetic')))
    return jobs

def prepare_event_revision(out,composition):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    config=json.loads(Path(composition).read_text(encoding='utf-8'));jobs=plan_event_jobs()
    out.mkdir(parents=True);write_jsonl(out/'jobs.events.jsonl',jobs)
    write_jsonl(out/'jobs.events.pilot.jsonl',[jobs[i] for i in (0,51,102,153)])
    slots=[s for j in jobs for s in j['metadata']['slots']]
    write_jsonl(out/'essay-slots.jsonl',slots)
    (out/'forbidden_entities.json').write_text(dumps(config['forbidden_entities'])+'\n',encoding='utf-8')
    report=dict(stage='event-planning-required',plan_version=2,training_ready=False,
                essay_slots=len(slots),concrete_events_available=0,essay_jobs_available=0,event_planning_jobs=len(jobs),
                additional_event_review_jobs_expected=900,cells=dict(Counter(f"{s['grade']}/{s['genre']}" for s in slots)),
                event_planning_max_new_tokens=sum(j['max_new_tokens'] for j in jobs),
                replaces='old 9000 essay generation jobs; old36 pilot is format evidence only',
                requirement='Only generated, validated, neighbor-reviewed concrete events can materialize essay jobs. Never count slots as independent works.',
                composition_sha256=file_sha(composition),outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def _load_rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]

def _bound_payload(job,output):
    if output.get('job_id')!=job['id'] or output.get('input_sha256')!=input_sha(job) or output.get('job_sha256')!=job_sha(job):
        raise ValueError('teacher hash/id mismatch')
    if output.get('finish_reason') not in ('eos','stop','eos_token'):raise ValueError('truncated teacher result')
    value=json.loads(output['raw_text'])
    if not isinstance(value,dict):raise ValueError('teacher result must be object')
    return value

def event_signature(event):
    # Deliberately excludes grade, genre, participants and item names as uniqueness keys.
    return '|'.join(event[k] for k in ('goal','obstacle','evidence','action','turn','outcome'))

def parse_event_plans(jobs_path,outputs_path,out,forbidden_path):
    """Freeze actual event candidates and cross-cell nearest-neighbor review jobs."""
    import re
    import math
    from collections import defaultdict
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    jobs=_load_rows(jobs_path);outputs=_load_rows(outputs_path);index={}
    for result in outputs:
        if result['job_id'] in index:raise ValueError('duplicate event-planner output')
        index[result['job_id']]=result
    if set(index)-{j['id'] for j in jobs}:raise ValueError('unknown event-planner output')
    forbidden=json.loads(Path(forbidden_path).read_text(encoding='utf-8'));events=[];rejected=[];event_batches=[]
    for job in jobs:
        ids={s['id']:s for s in job['metadata']['slots']}
        try:
            if job['id'] not in index:raise ValueError('missing planner output')
            value=_bound_payload(job,index[job['id']]);items=value['events'];declined=value['rejected']
            if not isinstance(items,list) or not isinstance(declined,list):raise ValueError('events/rejected must be lists')
            accounted=[e['id'] for e in items]+[r['id'] for r in declined]
            if len(set(accounted))!=len(accounted) or set(accounted)!=set(ids):raise ValueError('slot coverage mismatch')
            for item in items:
                if not all(isinstance(item.get(k),str) and 2<=len(item[k].strip())<=80 for k in EVENT_FIELDS):raise ValueError('incomplete concrete event fields')
                if item.get('cause_kind') not in CAUSE_KINDS or item.get('decision_kind') not in DECISION_KINDS or item.get('outcome_kind') not in OUTCOME_KINDS:raise ValueError('invalid causal category')
                text=dumps(item)
                if any(label in text for label in TASK_LABELS):raise ValueError('task marker inside event text')
                if any(name in text for name in forbidden) or re.search(r'1[3-9]\d{9}|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',text):raise ValueError('event identity leakage')
            if not all(isinstance(r.get('reason'),str) and r['reason'].strip() for r in declined):raise ValueError('rejection without reason')
        except (ValueError,TypeError,KeyError) as exc:
            rejected.extend(dict(id=did,reason=str(exc)) for did in ids);continue
        batch_ids=[]
        for item in items:
            event=dict(item,**{k:v for k,v in ids[item['id']].items() if k!='id'},scene=job['metadata']['scene'],
                       source_job_id=job['id'],source_job_sha256=job_sha(job),stage='candidate',event_review_pass=False)
            event['event_sha256']=sha(dumps(event));events.append(event);batch_ids.append(event['id'])
        event_batches.append(batch_ids);rejected.extend(declined)
    # Retrieve by functional bigrams; names, objects and grade are excluded from text.
    # This is a comparison graph, never an originality decision or grouping rule.
    vectors=[];posting=defaultdict(list);families=defaultdict(list)
    for i,event in enumerate(events):
        text=event_signature(event);tokens={text[n:n+2] for n in range(len(text)-1)}
        vectors.append(tokens)
        for token in tokens:posting[token].append(i)
        families[(event['cause_kind'],event['decision_kind'])].append(i)
    lookup={e['id']:i for i,e in enumerate(events)};reviews=[]
    for batch_ids in event_batches:
        if not batch_ids:continue
        primary={lookup[did] for did in batch_ids};neighbors=set()
        for i in primary:
            scores=defaultdict(float)
            for token in vectors[i]:
                matches=posting[token]
                if len(matches)>max(30,len(events)//6):continue
                weight=math.log((len(events)+1)/(len(matches)+1))**2
                for j in matches:
                    if j!=i:scores[j]+=weight
            family=families[(events[i]['cause_kind'],events[i]['decision_kind'])]
            # Force cross-cell opportunities even if surface vocabulary differs.
            for j in family:
                if j!=i and (events[j]['grade'],events[j]['genre'])!=(events[i]['grade'],events[i]['genre']):scores[j]+=.001
            best=sorted(scores,key=lambda j:(-scores[j],events[j]['id']))[:3]
            neighbors.update(best)
        members=sorted(primary|neighbors);brief=[{k:v for k,v in events[i].items() if k not in ('source_job_sha256','event_sha256','stage','event_review_pass')} for i in members]
        prompt=('审查具体事件计划，并跨年级/体裁比较近邻。主审ID必须逐条检查参与关系、物件特性、目标、阻碍、证据、行动、转折与结果是否自然适龄且因果成立。'
                '独立性取决于实际事件链，不能因姓名、物品、措辞、年级或体裁不同就算独立，也不能因为同场景/同主题就判重复。'
                '如果只是同一因果链的换包装，用duplicate_pairs指明具体相同情节；无法自然发生或未给具体因果则reject。'
                '输出唯一JSON {accepted_ids:[主审通过ID],rejected:[{id:主审拒绝ID,reason:具体理由}],'
                'duplicate_pairs:[{ids:[任意两个或更多输入ID],reason:具体相同因果链}],notes:审查说明}。'
                '主审ID必须恰好分到accepted_ids或rejected一次；近邻只用于比较、不代替它自己的主审。'
                '主审：'+dumps(batch_ids)+'。全部事件：'+dumps(brief))
        rid='event-review-'+sha('|'.join(batch_ids))[:20]
        reviews.append(dict(id=rid,task='writing_event_review',system=REVIEW_SYSTEM,prompt=prompt,max_new_tokens=2000,temperature=.1,
                            metadata=dict(stage='candidate',primary_ids=batch_ids,
                                          event_sha256={events[i]['id']:events[i]['event_sha256'] for i in members},
                                          comparison_scope='functional-bigram neighbors plus cross-cell causal-family candidates; not exhaustive semantic proof')))
    out.mkdir(parents=True);write_jsonl(out/'events.candidate.jsonl',events);write_jsonl(out/'events.rejected.jsonl',rejected)
    write_jsonl(out/'jobs.event-review.jsonl',reviews);write_jsonl(out/'planner.raw.jsonl',outputs)
    signatures=Counter(event_signature(e) for e in events)
    report=dict(stage='event-review-required',training_ready=False,concrete_event_candidates=len(events),
                distinct_exact_causal_signatures=len(signatures),event_review_jobs=len(reviews),rejected=len(rejected),
                comparison='cross-cell neighbors on functional fields; same scene alone never unions events',
                max_review_prompt_characters=max((len(j['prompt']) for j in reviews),default=0),
                inputs={str(p):file_sha(p) for p in (jobs_path,outputs_path,forbidden_path)},
                outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def materialize_event_essays(events_path,reviews_path,outputs_path,out):
    """Only validated/reviewed concrete event representatives produce essay jobs."""
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    events=_load_rows(events_path);jobs=_load_rows(reviews_path);outputs=_load_rows(outputs_path)
    by_id={e['id']:e for e in events};job_index={j['id']:j for j in jobs};seen=set();accepted=set();rejects=[]
    if len(by_id)!=len(events) or len(job_index)!=len(jobs):raise ValueError('duplicate event or review job id')
    for event in events:
        if sha(dumps({k:v for k,v in event.items() if k!='event_sha256'}))!=event['event_sha256']:
            raise ValueError('event content changed after candidate freeze')
    parent={did:did for did in by_id}
    def find(did):
        while parent[did]!=did:parent[did]=parent[parent[did]];did=parent[did]
        return did
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    for result in outputs:
        jid=result['job_id']
        if jid in seen or jid not in job_index:raise ValueError('duplicate/unknown event-review output')
        seen.add(jid);job=job_index[jid]
        try:
            value=_bound_payload(job,result);primary=job['metadata']['primary_ids']
            if any(did not in by_id or by_id[did]['event_sha256']!=h for did,h in job['metadata']['event_sha256'].items()):raise ValueError('event binding mismatch')
            good=value['accepted_ids'];bad=value['rejected'];pairs=value['duplicate_pairs']
            all_ids=good+[r['id'] for r in bad]
            if len(all_ids)!=len(set(all_ids)) or set(all_ids)!=set(primary):raise ValueError('primary event coverage mismatch')
            if not value.get('notes') or not all(r.get('reason') for r in bad):raise ValueError('review reasons missing')
            for pair in pairs:
                if len(pair['ids'])<2 or len(set(pair['ids']))!=len(pair['ids']) or not pair.get('reason') or not set(pair['ids'])<=set(job['metadata']['event_sha256']):raise ValueError('invalid duplicate event pair')
        except (ValueError,TypeError,KeyError) as exc:
            rejects.append(dict(job_id=jid,reason=str(exc)));continue
        accepted.update(good);rejects.extend(bad)
        for pair in pairs:
            for did in pair['ids'][1:]:union(pair['ids'][0],did)
    groups={};essay_jobs=[]
    for did in sorted(accepted):groups.setdefault(find(did),by_id[did])
    for event in groups.values():
        grade=event['grade'];genre=event['genre'];lo,hi=BANDS[grade]
        constraint={k:event[k] for k in EVENT_FIELDS if k!='originality_note'}
        prompt=(f'请为{grade}年级创作一篇{genre}短文，正文{lo}至{hi}字（含标点）。'
                '以下是本篇已核对的独立具体事件，必须保留它的关系、物性、目标、因果、行动转折和结果，不能套用另一篇万能情节：'+dumps(constraint)+
                f'生活区域：{event["scene"]}。'+genre_contract(genre)+
                ('低年级用短句写一个简单发现或一件小事；不要把素材字段逐项抄成报告。' if grade<=2 else '以实际细节组织文章，不空喊道理。')+
                '人物只用关系称呼，不使用姓名、学校名、地址或电话；标题自拟。'+output_contract())
        essay_jobs.append(dict(id=event['id'],task='writing_generate',system=SYSTEM,prompt=prompt,
                              max_new_tokens={1:900,2:1100,3:1400,4:1600,5:1900,6:2100}[grade],temperature=.8,
                              metadata=dict(stage='candidate',plan_version=2,source_kind='synthetic',grade=grade,genre=genre,
                              length_band=[lo,hi],scene=event['scene'],event=constraint,event_sha256=event['event_sha256'],
                              event_group=find(event['id']),cause_kind=event['cause_kind'],decision_kind=event['decision_kind'],
                              license='project-synthetic',event_neighbor_review_pass=True)))
    counts=Counter(f"{j['metadata']['grade']}/{j['metadata']['genre']}" for j in essay_jobs)
    out.mkdir(parents=True);write_jsonl(out/'jobs.new.jsonl',essay_jobs);write_jsonl(out/'events.source.jsonl',events)
    write_jsonl(out/'event-review.ledger.jsonl',[dict(id=e['id'],event_sha256=e['event_sha256'],event_review_pass=e['id'] in accepted,
                                                  event_group=find(e['id']),chosen_representative=any(j['id']==e['id'] for j in essay_jobs)) for e in events])
    write_jsonl(out/'reviews.raw.jsonl',outputs);write_jsonl(out/'rejected.jsonl',rejects)
    report=dict(stage='essay-generation-candidate',training_ready=False,event_candidates=len(events),event_review_accepted=len(accepted),
                event_representatives=len(groups),essay_jobs=len(essay_jobs),cells=dict(counts),
                missing_event_review_jobs=sorted(set(job_index)-seen),
                cells_below_planned_250=[f'{g}/{ge}' for g in range(1,7) for ge in GENRES if counts[f'{g}/{ge}']<250],
                warning='event reviews do not certify original finished works; full article semantic/diversity/independent audit gates remain',
                inputs={str(p):file_sha(p) for p in (events_path,reviews_path,outputs_path)},
                outputs={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');return report

def legacy_jobs(path):
    source_sha=file_sha(path); sources=[]; jobs=[]
    with Path(path).open(encoding='utf-8') as f:
        for line_no,line in enumerate(f,1):
            row=json.loads(line)
            if row.get('subject')!='writing':continue
            messages=row.get('messages',[])
            if len(messages)!=2 or [m.get('role') for m in messages]!=['user','assistant']:
                raise ValueError(f'legacy writing must be single complete pair: {line_no}')
            original=messages[1]['content']; instruction=messages[0]['content']
            sid=f'legacy-{len(sources):04}'
            sources.append(dict(document_id=sid,source_path=str(path),source_file_sha256=source_sha,source_line=line_no,
                                source_row_sha256=sha(dumps(row)),original_row=row,original_body=original,
                                original_body_sha256=sha(original),source_kind='legacy-student-research',
                                license='BNU teaching/research only; source attribution required; upstream mix unverified',
                                attribution='北京师范大学未来教育高精尖中心“基础教育跨越式发展创新试验研究”项目'))
            # Names, phone-like numbers and school identifiers are removed only from teacher upload;
            # untouched original remains local, with mappings for audit.
            import re
            redactions=[]
            text=original
            for pattern in (r'1[3-9]\d{9}',r'[\u4e00-\u9fff]{2,15}(?:小学|中学|学校)',r'(?:我叫|姓名[：:])([\u4e00-\u9fff]{2,4})(?=[，。；\s])'):
                def redact(m):
                    redactions.append(dict(before=m.group(),after='某同学或学校'))
                    return '某同学或学校'
                text=re.sub(pattern,redact,text)
            sources[-1]['teacher_redactions']=redactions
            prompt=('逐篇校对以下已有学生作文，只保留适合小学教学的内容。检查错字、题文、人称、因果、数字、结尾完整性、循环重复、隐私；'
                    '保留原事件，不凭空救活不通的文章。轻度错误可编辑；结构严重混乱、缺重要情节、信息不能确认则拒绝，不把病文当金标。'
                    '按实际难度标年级和六种体裁之一（记叙/写人/写景/状物/想象/应用文），不能猜作者真实身份。'
                    '题目要求：'+instruction+'\n原文：'+text+'\n'+output_contract())
            jobs.append(dict(id=sid,task='writing_edit',system=EDIT_SYSTEM,prompt=prompt,max_new_tokens=2600,temperature=0.2,
                             metadata=dict(stage='candidate',document_id=sid,source_kind='legacy-student-research',
                                           original_body_sha256=sha(original),source_file_sha256=source_sha,
                                           license=sources[-1]['license'],teacher_redactions=redactions)))
    return sources,jobs

def prepare(out,legacy,composition,per_cell=250):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    config=json.loads(Path(composition).read_text(encoding='utf-8'))
    forbidden=config['forbidden_entities']
    new=plan_new(per_cell,forbidden); sources,old=legacy_jobs(legacy)
    out.mkdir(parents=True)
    write_jsonl(out/'jobs.new.jsonl',new)
    write_jsonl(out/'jobs.pilot.jsonl',[j for j in new if j['id'].endswith('-000')])
    write_jsonl(out/'jobs.legacy.jsonl',old)
    write_jsonl(out/'legacy.sources.jsonl',sources)
    (out/'forbidden_entities.json').write_text(dumps(forbidden)+'\n',encoding='utf-8')
    manifest=dict(stage='candidate',training_ready=False,teacher='private GPU Qwen2.5-7B-Instruct; coordinator pins files',
                  new_jobs=len(new),legacy_jobs=len(old),cells=dict(Counter(f"{j['metadata']['grade']}/{j['metadata']['genre']}" for j in new)),
                  max_new_output_tokens=sum(j['max_new_tokens'] for j in new),job_sha256_contract='SHA256 UTF8 json.dumps(job, ensure_ascii=False, sort_keys=True, separators=(comma,colon))',
                  input_sha256=dict(legacy=file_sha(legacy),composition=file_sha(composition)),
                  split_policy='cluster before split; opened-dev and construction-isolated only, no global blind claim',
                  output_files={p.name:file_sha(p) for p in out.iterdir() if p.is_file()})
    (out/'manifest.json').write_text(dumps(manifest)+'\n',encoding='utf-8')
    return manifest

def prepare_references(out,composition):
    """Freeze all substantive eval assistant texts from the owning composition list."""
    import re
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    config=json.loads(Path(composition).read_text(encoding='utf-8')); rows=[]; sources=[]
    for source_i,source in enumerate(config['eval_sources']):
        path=Path(source['path']); count=0
        with path.open(encoding='utf-8') as f:
            for line_i,line in enumerate(f,1):
                row=json.loads(line)
                for message_i,m in enumerate(row.get('messages',[])):
                    if m.get('role')!='assistant':continue
                    body=re.sub(r'\s+','',m.get('content',''))
                    if len(body)<60:continue
                    rows.append(dict(document_id=f'eval-{source_i}-{line_i}-{message_i}',body=body,
                                     source_path=str(path),source_line=line_i,source_name=source['name']))
                    count+=1
        sources.append(dict(path=str(path),sha256=file_sha(path),substantive_assistant_texts=count))
    out.mkdir(parents=True)
    write_jsonl(out/'external.documents.jsonl',rows)
    result=dict(stage='reference-only',composition_sha256=file_sha(composition),sources=sources,
                references=len(rows),external_documents_sha256=file_sha(out/'external.documents.jsonl'),
                scope='current owning composition eval sources only; history outside this list remains unaudited')
    (out/'manifest.json').write_text(dumps(result)+'\n',encoding='utf-8');return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--legacy',type=Path,default=ROOT/'data/elementary-comprehensive-v3/train.jsonl')
    parser.add_argument('--composition',type=Path,default=ROOT/'out/course-expansion-20261203/composition-inputs.json')
    parser.add_argument('--per-cell',type=int,default=250)
    parser.add_argument('--references-only',action='store_true')
    parser.add_argument('--event-plan-v2',action='store_true')
    parser.add_argument('--body-pilot-v3',action='store_true')
    parser.add_argument('--body-grid-v4',action='store_true')
    parser.add_argument('--legacy-body-pilot',action='store_true')
    parser.add_argument('--body-batch-v5',action='store_true')
    parser.add_argument('--plain-body-cards',action='store_true')
    parser.add_argument('--reading-fiction-source-jobs',type=Path)
    parser.add_argument('--temperature',type=float,default=.7,help='plain-body card generation only')
    parser.add_argument('--legacy-editor-retry',action='store_true')
    parser.add_argument('--legacy-plain-batch',action='store_true')
    parser.add_argument('--legacy-count',type=int,default=200)
    parser.add_argument('--legacy-source-ledger',type=Path,default=ROOT/'data/balanced-writing-v1/plan/legacy.sources.jsonl')
    parser.add_argument('--legacy-grade-map',type=Path,default=ROOT/'data/balanced-writing-v1/legacy-body-pilot-v1/frozen/legacy1939-grade-map.local-only.jsonl')
    parser.add_argument('--exclude-legacy-sources',type=Path,default=ROOT/'data/balanced-writing-v1/legacy-body-pilot-v1/frozen/sources.local-only.jsonl')
    parser.add_argument('--editor-sources',type=Path,default=ROOT/'data/balanced-writing-v1/legacy-body-pilot-v1/frozen/sources.local-only.jsonl')
    parser.add_argument('--content-cards',type=Path,default=ROOT/'data/balanced-writing-v1/body-batch-v5/cards.source.tsv')
    parser.add_argument('--scope-policy',type=Path,default=ROOT/'data/balanced-writing-v1/scope-v2/contract.json')
    parser.add_argument('--bnu-source',type=Path,default=Path('D:/workspaces/GolandProjects/tinygpt-go/data/essays/bnu.jsonl'))
    parser.add_argument('--legacy-selection',type=Path,default=ROOT/'data/balanced-writing-v1/legacy-body-pilot-v1/selection.preview.local-only.jsonl')
    parser.add_argument('--source-writing-jobs',type=Path,default=ROOT/'data/balanced-writing-v1/plan/jobs.pilot.jsonl')
    parser.add_argument('--parse-event-jobs',type=Path)
    parser.add_argument('--event-outputs',type=Path)
    parser.add_argument('--forbidden',type=Path)
    parser.add_argument('--materialize-events',type=Path)
    parser.add_argument('--event-review-jobs',type=Path)
    parser.add_argument('--event-review-outputs',type=Path)
    args=parser.parse_args()
    if args.legacy_plain_batch:result=prepare_legacy_plain_batch(args.out,args.bnu_source,args.legacy_source_ledger,args.legacy_grade_map,args.exclude_legacy_sources,args.forbidden or ROOT/'data/balanced-writing-v1/plan/forbidden_entities.json',args.legacy_count)
    elif args.reading_fiction_source_jobs:result=prepare_reading_fiction_boundary(args.reading_fiction_source_jobs,args.out)
    elif args.plain_body_cards:result=prepare_plain_body_cards(args.out,args.content_cards,args.scope_policy,args.temperature)
    elif args.legacy_editor_retry:result=prepare_legacy_editor_retry(args.out,args.editor_sources)
    elif args.body_batch_v5:result=prepare_bounded_body_batch(args.out,args.content_cards,args.scope_policy)
    elif args.legacy_body_pilot:result=prepare_legacy_body_pilot(args.out,args.bnu_source,ROOT/'data/balanced-writing-v1/plan/legacy.sources.jsonl',args.legacy_selection)
    elif args.body_grid_v4:result=prepare_body_grid_revision(args.out)
    elif args.body_pilot_v3:result=prepare_body_pilot_revision(args.out,args.source_writing_jobs)
    elif args.event_plan_v2:result=prepare_event_revision(args.out,args.composition)
    elif args.parse_event_jobs:
        if not args.event_outputs or not args.forbidden:parser.error('event parsing requires --event-outputs and --forbidden')
        result=parse_event_plans(args.parse_event_jobs,args.event_outputs,args.out,args.forbidden)
    elif args.materialize_events:
        if not args.event_review_jobs or not args.event_review_outputs:parser.error('materializing events requires both event review paths')
        result=materialize_event_essays(args.materialize_events,args.event_review_jobs,args.event_review_outputs,args.out)
    else:result=prepare_references(args.out,args.composition) if args.references_only else prepare(args.out,args.legacy,args.composition,args.per_cell)
    print(dumps(result))

if __name__=='__main__':main()
