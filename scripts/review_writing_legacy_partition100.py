"""Independent full-prose receipts for one explicitly assigned 100-work partition.

The judgments below were authored after reading all 100 actual bodies. This is
an evidence-bound receipt writer, not a program that infers prose quality.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path

from curate_balanced_writing import DRAFT_RUBRIC,body_receipt_flags

SOURCE=Path('data/balanced-writing-v1/body-batch-v5/remaining200-independent-review-inputs/legacy_review.input.actual100.jsonl')
SOURCE_SHA='6f97e08d16adf0a3ee67b5b3abb7fc464a6b60e48942cbf00a0b70a4b94cc43c'

ACCEPT={
1:'姐姐等试读、轻声纠音、点头的动作围绕耐心展开，低年级短写话有完整感受。',
2:'以我为值日生刻画细心，移本、擦桌、提醒连贯；写自己也属于写人，不因与卡片人称不同机械否定。',
4:'约好一起看书、按时带来并主动说折痕，守约主题与实际故事一致；不强行要求复写卡片归还情节。',
5:'栏杆亮光、晾绳细影、树叶构成短景物写话；小树苗/伴舞是比喻拟人，不当现实物理断言。',
6:'砖边、近花、树荫、小路与远处同学构成近远描写，未编具体花名。',
8:'门关、声音减少、工具、水珠、明亮窗外收束在放学走廊景物，叙述站位无冲突。',
11:'留言有收件人、明早改午间、请确认与未回复不算同意，落款同学及5月14日齐全。',
12:'毛巾绒圈、缝线、湿后颜色和擦手用途连贯，比较母亲手工属于形象描写。',
13:'帽檐、调节带、遮光体验组成完整低年级状物；鸟嘴是外形比喻。',
14:'描写自己雨衣结构和一次穿着感受，未声称所有天气永不漏水；小勇士是比喻。',
15:'拉链、内袋、零钱用途明确；结尾明确就像宝物，是比喻而非钱包真的会找钱。',
16:'湿软布托叶轻擦、洗布再擦，叶面变净，动作与结果连贯。',
17:'剪纸后扫碎片、发现鞋底纸片再放纸篓，清理事件完成，无数量矛盾。',
18:'先提醒同桌再挪自己的书，让杯子离桌边更稳，行为主体及结果清楚。',
19:'家人陪坐看鸟、鸟飞后放回凳子，未让孩子踩凳攀窗，短叙事收束。',
20:'保洁叔叔设提醒、换小布、查水迹后收工具，细心性格由具体动作体现。',
21:'体育委员示范、询问、试走，再正式游戏，人物做事次序明确。',
22:'小明由抢话到听完再说的转变有事件连接，虽简略但不是永远完美人物。',
23:'未开市摊位、空筐、扫痕和推车声呈现清晨景物变化。',
24:'长椅阴阳两侧、落叶形状和鸟停飞构成可独立使用的低年级景物描写。',
25:'叙述者走在石板路，落叶声、风卷叶与远处绿色并置；未把秋天概括为全部枯黄。',
26:'阅读区光线、桌椅、轻声、窗外影子为主，人物进入仅作观察线索。',
30:'描写本人书包扣件配合、开合和磨痕；没有推广成所有扣子的统一结构。',
31:'课程表按日/课次排列，查当天相应格，结构与用途相符。',
32:'纸风车有叶片、中心固定和风来转停风止，拟鸟为比喻，未说永动。',
33:'纸筒中空、可开盖、卷画放取与使用痕迹，状物目的明确。',
34:'同伴脚累后换坐着传词游戏，协商到共同参与有收束，不强迫负伤者跑步。',
35:'挪书包腾位置、等坐稳再摆材料，人数缺一并不与为到场者让桌面冲突。',
38:'以我为知错会道歉的人物中心，通过玩笑失分寸到停下道歉表现变化；第一人称不是人称错误。',
39:'记分者我即小明，发现漏分后告知老师按记录重报，身份及纠正过程一致。',
41:'作为独立虚构城市桥景可读，车行桥旁有人行空间并非必然矛盾；不因未照抄桥下车灯机械拒绝。',
42:'雪面、脚印、露出的栏杆构成可用短描写；仅作为描写片段，不称完整三年级长习作。',
43:'围绕风停后声音渐静、落叶和竹林感受展开，跳动光影可作修辞，不当恒定光学命题。',
45:'正文实际是带示例的观察记录填写说明，区别亲见/转述和待查；方法类不用信件称呼结尾套格式。',
47:'部件和跳绳感受可作状物片段；不当通用器械说明。绳中金属环是作者描述的个体物件，未证实为普遍结构。',
51:'仅记录杯壁过一会儿没那么热的当次感受，并承认原因不明；不据此推出普遍结论，按实验观察片段保留。',
52:'先问公用剪刀规则、留教室完成、归位的目标实际完成，角色和规则一致。',
53:'先交代输球和归还，再回忆没看清传球方向，倒叙本身不算因果错误；按事件片段保留而非完整扩写长文。',
55:'先记想法等别人说完，发言时归纳不同意见，耐心人物主题和情节完整。',
56:'旧墙、门环、石阶草、车声再到庭院，空间推进与写景目的相符，未编真实地名年代。',
58:'风、天暗、收衣、落雨有时间推进，只是当次院落，不作单征兆天气定律。',
63:'双层开口、外常用内小物的结构用途清楚，人物感受属状物常用收束，没有循环回到未完成目标。',
64:'具体刻度杯的读数与倾斜难读相符；未给医学饮水量处方，不能把一般使用感受误作健康建议。',
68:'第三人称互助叙事交代任务、未知题需问老师和完成后反馈，有完整事件；不按源卡第一人称硬拒。',
69:'师傅多次检查再发现低气压并补气，还检查其他部位；没有凭一声就断言所有问题。个案非通用维修诊断。',
70:'征求意见、留下旧箱、成人改作台灯的虚构经历连贯，不包含儿童电器改装教程。',
71:'纸杯可作结构模型材料，文中未提供可判为错误的具体结构定律；重点是记录失败、调整与合作，成功口号属于人物鼓励，不作保证算法。',
73:'傍晚暖色、灯影、叶子与离开按时间写河景，颜色和倒影的形象说法不作叶色瞬间生理改变的断言。',
74:'由远桥到桥面、水影与改变角度观察，普通虚构景物有完整收束，未出现危险伸手机任务。',
77:'作为一次试填问题的小结报告，有两人理解不同、修词补选项及限制，不把小样本说成全体认可。',
82:'忘词后看卡、冷静接回、结束复查不清处，事件目标完成，回看卡片与因果连贯。',
83:'先怀疑后到现场看贴纸投影、触摸核对再更正判断；不把最初疑似裂缝定成墙体损坏。',
84:'旧作局部修补、保留画面并明示修补，成人式宏大感受并非事实错误，未冒称全新作品。',
86:'对时间有限同伴调整任务的对话可作写人片段；尚无实际完成后的情节，不计完整六年级习作。',
87:'近树远山、雨变小后的轮廓与感受作为当次景物书写，不编通用气象规律。',
88:'渐少的读者、声音和光斑到作者离开收束；只有窗边人仍读书不等于当时室内仅一人，未误报人数矛盾。',
89:'仅两句呈现清扫后湿痕、叶声，是可用景物片段；保持六年级来源，不称完整高年级作文。',
91:'可作为带日期的观察活动记录/小结，包含所见、交流不同关注点及收获；没有声称模型做图像识别。',
94:'核对盒中物品后更换可擦标签，标签只是识别用途、不改变物品本身，中心明确。',
96:'以折痕海报及其活动信息为观察对象，后续讲座发生是虚构情节推进，不是助手假执行外部动作。',
98:'面对批评先问不清处、补大字地点再获反馈，任务实际完成、角色清楚。',
99:'旧通知先核发布日期再问老师、等本次正式公布，未以转发当已核实。上午未定下午公布可在叙事中成立。',
100:'因当日时间选剪贴、保留缝制下次试，未把另一方案断为错误；没有把当日部分选择说成方案全错。',
}

# decision, [(rubric-key, exact quote or empty if missing, reason)], summary
NONACCEPT={
3:('reject',[('age_appropriate','他先找来了椅子，然后踩上去拿到了盒子','低年级够高物件自行踩椅，正文却直接认证“这样既安全”，不能把未说明稳固/成人协助的攀高当安全范例。'),('facts_constraints','这样既安全又方便','安全性没有由情境证明，与原定请家人取高物的教育目的冲突。')],'攀高安全断言是实质问题，不按加字小修放行。'),
7:('minor_edit',[('perspective_consistent','我们从远处走来，听到的脚步声渐渐变小','同一移动叙述者自己的脚步声被写成远去消失，观察站位不清；可改为看见有人走过、听其脚步渐远。')],'场景有用，只需把脚步主体改清。'),
9:('minor_edit',[('complete_ending','','便条有收件人和归还安排，但缺署名与日期；源已有同学、5月7日，可明确补落款，不补新事实。')],'完整便条需补发件落款及日期。'),
10:('minor_edit',[('complete_ending','','感谢卡正文明确，但缺署名和日期；源已给同学、5月12日。')],'感谢目的成立，补卡片落款。'),
27:('minor_edit',[('complete_ending','','通知以明天为时间却缺发文落款与日期；源已给手工小组、5月15日。')],'保活动安排，补组织及发布日期。'),
28:('minor_edit',[('complete_ending','','明天下午清理通知缺发布主体和日期；源已有班长、5月20日。')],'清理顺序具体，补通知落款。'),
29:('minor_edit',[('complete_ending','','明天暂停后天恢复的通知缺落款和日期；源已有图书角小组、5月23日。')],'借还安排可用，补通知日期/组织。'),
36:('reject',[('numbers_consistent','后来上课了，我发现另一只手套不见了，就仔细对比了两只手套的袖口缝线','一只已经不见却马上有两只可供比较，缺少找回环节，数量状态冲突。'),('causal_coherence','才发现另一只手套不是我的','不见/拿错两条状态混在一起，失主线索无法由当前物品数量支撑。')],'手套事件核心数量/归属链不清，不能只加字称完成。'),
37:('minor_edit',[('language_correct','今天是轮到小华做值日组长','“是轮到”搭配不当，应为“今天轮到”。')],'人物组织行动完整，修一处句法。'),
40:('minor_edit',[('language_correct','仿佛在跳动的舞蹈','“在跳动的舞蹈”搭配残缺，可改“仿佛在跳舞”。')],'按芦苇描写片段保留，不称完整长习作。'),
44:('minor_edit',[('complete_ending','','邀请信缺发起组织落款与发文日期；源已有展示小组、5月25日。')],'活动邀请事项和自愿确认已表达，补信尾落款。'),
46:('minor_edit',[('complete_ending','','倡议书有称呼/建议/呼吁，但无署名与日期；源已有展示小组、6月1日。')],'文明参观建议清楚，补倡议署名日期。'),
48:('reject',[('facts_constraints','印泥就会均匀地附着在印章垫上','把印章垫和印章混淆；用于沾印泥的是印章，不是把垫再沾一遍。'),('causal_coherence','只需要在纸张上轻轻一按，就能留下一个清晰的红色印记','承接的主语仍是垫，漏了印章及其图案面，操作角色失真。')],'真实文具操作的主体混乱，隔离，不能当状物知识范文。'),
49:('minor_edit',[('language_correct','就像在给书拍照留念','透过书套看到封面不具备拍照留念的记录含义，这个比喻无共同特征，可删去或换为给书穿透明外衣。')],'结构内容可用，按状物片段修不贴切比喻。'),
50:('reject',[('facts_constraints','大的孔会发出低沉的声音，而小的孔则会发出清脆的高音','把口琴音高归成外部孔径大小，混淆簧片发声与孔道，不能以此作真实乐器知识。')],'科学结构解释实质错误，不补写未知型号结构。'),
54:('minor_edit',[('language_correct','不是搓圆了就是刻坏了','搓圆本是目标却被并列为失败，应改“不是搓不圆，就是刻坏了”。')],'局部漏否定字可修；按写人动作片段保留，不补造完整实验结局。'),
57:('minor_edit',[('perspective_consistent','走出校门，一片朦胧的雾气笼罩着整个校园','已到学校又走出校门、接着到校内运动场，入口方向错，可将出改进。')],'主要晨雾描写完整，修一处方向词，不重写全文。'),
59:('minor_edit',[('complete_ending','','班会交流通知缺发布组织和日期；源已有班委、6月4日。')],'观察/猜测/待查交流安排可用，补落款。'),
60:('minor_edit',[('complete_ending','','搬回通知缺落款和日期；源已有展示小组、6月6日。'),('facts_constraints','按照小组分配的时间表','正文引用时间表却没附表/来源，独立通知应附真实时段表或明确在哪查看，不凭审稿捏造时段。')],'通知主体有用，需补真实附件指向及落款后再审。'),
61:('reject',[('causal_coherence','忘记给杯子盖上盖子，导致土壤散落出来','没有倾倒/翻动等连接，未盖种植杯盖本身不推出土壤散落，把无因果关系写成实验失败原因。')],'活动反思中的实质因果失真，不以总结格式整齐通过。'),
62:('minor_edit',[('no_repetition','通过这个实验，我知道了放大镜可以让我们更仔细地观察到平时看不见的东西。通过这次观察，我对放大镜有了更深的理解。','相邻两次总结同一观察结论，后面再次重复看文字/细节，可删去一层重复总结；距离模糊是本次观察，不断言一般单调定律。')],'个体观察可用，缩掉重复总结不改科学事实。'),
65:('reject',[('perspective_consistent','发现了落在椅子上的排练稿','前说在椅子上，随后改说椅子下面，关键寻回位置冲突。'),('causal_coherence','稿子就躺在椅子下面','解释坐着找不到的因果与上文椅子上相互矛盾，核心寻稿链需重审。')],'稿件位置是情节核心，不能将相互冲突空间当成功寻回。'),
66:('reject',[('facts_constraints','剪出四个相同的三角形纸片，然后用小木棍穿过中心点固定','没有折出角度/叶片连接和可转动支点，却以穿中心固定直接保证可吹转，不构成可核的真实风车做法。'),('causal_coherence','只见风车缓缓转动起来','成功效果未由给定制作结构支撑，不能以成功结局反证步骤正确。')],'真实制作说明在叙事内仍需结构正确，不捏造执行成功。'),
67:('minor_edit',[('language_correct','她当时说的话是','后文教学目标称转述，但这里以引号标成逐字原话；可改“她确认的大意是”并用间接叙述，区分原话/转述。')],'核对行动完整，需把逐字引语与确认大意的术语层次修清。'),
72:('reject',[('facts_constraints','坐在单杠上，小心翼翼地尝试着做引体向上','引体向上从悬垂拉起，不是坐在杠上；真实体育动作位置失真。'),('causal_coherence','随着第一缕阳光照进器械区','开篇已阳光洒入，太阳升高后又“第一缕”，时间推进回退。')],'实际动作和时间链都有问题，不用景物修辞掩盖。'),
75:('reject',[('facts_constraints','根据《城市规划》第3章第10条，此处应为25平方米','虽在假设例子中，却生成具体貌似可核的书名章条作为未提供的查证依据；教授留痕不能示范造来源。')],'应给真实提供的来源或显式占位，未知引据不能认作正确校验范文。'),
76:('reject',[('topic_alignment','关于即将到来的科技节','取消通知突然加入另一机器人比赛，长段脱离原目标，还给未提供的联络占位。'),('facts_constraints','收到本通知后，请回复是否能参加','原分享已取消且新时间未知，不能要求确认能否参加未定安排。'),('complete_ending','[科技社团负责人电话]','保留不可使用的电话占位，独立实用文书未完成。')],'目的漂移和实用安排不完整，非补个标点可解决。'),
78:('reject',[('genre_appropriate','我决定记录下今天在班上的经历','正文是经历叙述，未给可使用的三类记录方法或分类结果，不能当本批实用说明文书。'),('topic_alignment','看来，我们每个人看到的东西都不一样','结论变成观察内容不同，并未实际区分亲见、转述与解释中的冲突如何保留查证。')],'保留原grade/请求genre；实际更近记叙，不能为补应用文配额重新归为通过。'),
79:('reject',[('facts_constraints','无论板面上有多少粉笔灰，只要轻轻一擦，就全部消失了','无条件彻底清洁的真实功能断言不成立，违背具体观察的范围；不是明确幻想/比喻。')],'文具功能被绝对化，隔离而非据此教“全部一擦净”。'),
80:('reject',[('facts_constraints','就会拿起粉笔，在上面写字或者画图','小白板用粉笔作常规书写，混淆白板与黑板用具；正文没有特殊粉笔白板的材料说明。')],'短状物片段可保范围，但真实工具匹配错误不因此通过。'),
81:('reject',[('causal_coherence','我会忘记拿走某个工具，这时就可以看到那个格子里空着的地方','忘记拿走应仍留在格中，空格只能说明工具不在；物品状态与原因反转。')],'空格清点是主旨，核心因果反转需隔离。'),
85:('reject',[('causal_coherence','我当时确实不小心碰到了模型，但我不愿意承认','叙事证明我确有过失且隐瞒，却以面对误解/解开误会作结，没有建立谁被错怪的事件。'),('topic_alignment','面对误解时，应该主动沟通','实际主题是承认责任，结尾误把查出真实过失等同解除误解，人物立意与情节不符。')],'不能靠题名和道理把责任承认包装成误会解开。'),
90:('reject',[('perspective_consistent','我们走出教室','已经写我们走出，后面无返回却又我和同学坐在室内；主体空间状态反复。'),('causal_coherence','教室里只剩下我和几个同学','离开、室内剩我、再离开没有衔接，活动室收束目标循环。')],'空间/离开状态冲突，不把多段套话当完成结尾。'),
92:('reject',[('numbers_consistent','请了两位同学试读','只请两位，后面两位持一种理解另两位持另一种理解，实际变四人。'),('numbers_consistent','而另外两个同学则认为','与前面的试读人数相矛盾。')],'试读结果是小结核心，人数不一致不能据总结口号通过。'),
93:('reject',[('language_correct','但说明结构限制，不夸能承重任何物件','把生成卡片的写作指令复制进正文，破坏状物叙述。'),('facts_constraints','纸飞机不能承载任何物体','从不夸能承重任意物变成完全不能承载任何物，绝对否定不成立。')],'指令泄漏加真实功能过度断言，不仅是结尾短或字数问题。'),
95:('reject',[('causal_coherence','每次按动按钮，红色的指示灯就会亮起来','先规定每次按都录音亮灯，后面同一按键又播旧声音或不亮灯，模式/操作没有区别交代。'),('facts_constraints','每次按下按钮，那个笑声就会再次回荡在我的耳边','与前述每次按都录当前声音冲突，不能据此称已了解工作原理。')],'录音/重放动作映射混乱，不以作用总结当结构知识正确。'),
97:('minor_edit',[('language_correct','虽然没有用劳动来做一个宏大的总结，但我们觉得这样处理已经足够了','将写作卡“不用劳动做宏大总结”的元指令转成正文自评，删去该句即可保留原故事。')],'观察松椅报告管理人而未假修好正确，去指令化自评后可重审。'),
}

FRAGMENTS={40,42,47,49,51,53,54,80,86,89}


def file_sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def build():
    assert file_sha(SOURCE)==SOURCE_SHA
    docs=[json.loads(x) for x in SOURCE.read_text(encoding='utf-8').splitlines()]
    assert len(docs)==100 and set(ACCEPT)|set(NONACCEPT)==set(range(1,101)) and not set(ACCEPT)&set(NONACCEPT)
    out=Path(docs[0]['review_assignment']['output_path']);assert not out.exists()
    receipts=[]
    for i,doc in enumerate(docs,1):
        assert doc['review_assignment']['assigned_to']=='legacy_review'
        assert Path(doc['review_assignment']['output_path'])==out
        assert hashlib.sha256(doc['body'].encode()).hexdigest()==doc['body_sha256']
        rubric={k:True for k in DRAFT_RUBRIC};issues=[]
        if i in ACCEPT:decision='accept';reason=ACCEPT[i]
        else:
            decision,problems,reason=NONACCEPT[i]
            for key,quote,why in problems:
                assert quote=='' or quote in doc['body'] or quote in doc['title']
                rubric[key]=False;issues.append({'key':key,'quote':quote,'reason':why})
        scope='独立描写片段/扩写素材' if i in FRAGMENTS else doc['source_metadata']['intended_artifact_scope']
        actual='记叙' if i==78 else doc['genre']
        row={'document_id':doc['document_id'],'body_sha256':doc['body_sha256'],'decision':decision,
          'actual_genre':actual,'requested_genre':doc['genre'],'grade':doc['grade'],'artifact_scope':scope,
          'rubric':rubric,'issues':issues,'scope_reason':reason,
          'reviewer':'Codex legacy_review; AI independent full-text audit, not Qwen self-review or human expert certification',
          'reviewed_full_prose':True,'source_partition_sha256':SOURCE_SHA,
          'source_row_sha256':hashlib.sha256(json.dumps(doc,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
          'source_unchanged':True,'prose_was_not_edited':True,'training_ready':False,'deployment':False}
        if i==50:row['fact_references']=[{'title':'HOHNER Harmonica Service C05 Reed Offsetting','url':'https://hohner.de/fileadmin/documents/service/harmonica/clean-maintain/EN/C05-Reed_Offsetting.pdf','use':'primary manufacturer explanation: vibrating reeds create notes; not outer-hole size as pitch rule'}]
        assert not body_receipt_flags(row,doc,doc['review_assignment']['artifact_scopes'])
        receipts.append(row)
    with out.open('x',encoding='utf-8',newline='\n') as f:
        for row in receipts:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n')
    manifest={'source_sha256':SOURCE_SHA,'review_file':str(out),'review_file_sha256':file_sha(out),'reviewed_full_bodies':100,
      'decisions':dict(Counter(r['decision'] for r in receipts)),'by_grade_decision':dict(Counter(f"G{r['grade']}/{r['decision']}" for r in receipts)),
      'accepted_scopes':dict(Counter(r['artifact_scope'] for r in receipts if r['decision']=='accept')),
      'fragment_receipts':sum(r['artifact_scope']=='独立描写片段/扩写素材' for r in receipts),
      'source_grade_was_preserved':True,'source_genre_not_rewritten':True,'all_issue_quotes_verified':True,
      'reviewer_scope':'independent AI reading of actual prose; no Qwen pass inherited','source_unchanged_after_review':file_sha(SOURCE)==SOURCE_SHA,
      'training_ready':False,'deployment':False,'script_sha256':file_sha(__file__)}
    path=out.with_suffix('.manifest.json');assert not path.exists();path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=='__main__':build()
