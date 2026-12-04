import collections
import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
SRC = ROOT/'data/balanced-writing-v1/body-batch-v9/last50-root-editor-v1/edits.actual25.candidate.jsonl'
RAW = ROOT/'data/balanced-writing-v1/body-batch-v9/first100-full-review-input-v1/all100.full-review.input.jsonl'
EXPECTED = '355ca22d51738f98038bbf4f43763dfaa99114db96fca22dfea2a895740b8847'
RAW_SHA = 'e428ec56cb2aaa864a6ff782ca3137e98f17063240afa154b936e6d120858af8'

def sha(b): return hashlib.sha256(b).hexdigest()
def canon(o): return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def objsha(o): return sha(canon(o).encode())

# The reviewer read both complete bodies and every operation before authoring these notes.
# Status here is the edited candidate's content, not a reassessment of original teacher success.
NOTES = {
51: ('accept', '补脑功效已改成圆滚滚的绰号对话，引号已规范。外公递土豆、孩子取玉米、外公放入篮子持有连续；毛毛虫与老山羊明示绰号，甜与绿外形不当植物分类。', ['这叫‘金蛋蛋’，圆滚滚的，比石头可爱多了！','那就叫‘毛毛虫’吧','把“毛毛虫”玉米放进篮子里'], '部分细节变体：胖石头由我提出，外公改称金蛋蛋，而非原卡由外公说胖石头。幽默人物核心成立，后续query不能把原卡每个归属当已实现。'),
53: ('accept', '仅规范闭引号，不改变文学语义。空场、星星可作逗趣和假设，驴偶示范马跑及仿佛骏马是舞台读法；不硬判光学和物种矛盾。第一句已经提问，随后影偶转身，原卡的提问后示范有依据。', ['教室里怎么就我们三个呀？','驴子便活灵活现地转了个身','仿佛真有一匹骏马','哪怕台下坐的是星星'], '原卡核心符合。此处修正本人前一独立裁决仅盯后段“累吗”而错误单列顺序偏离的附注；旧收据保留，不覆盖。'),
57: ('accept', '滚动声澄清为摩擦及口中拟声，保留纸盒假火车的想象。大熊在宽鞋盒，大家轮流报站，纸盒不出地垫，人未坐盒。谁也没伸手是看向熊的当时，后段推拉在后续时刻，可成立。', ['发出轻轻的摩擦声','谁也没有伸手去碰那个纸盒子','随着我们的推拉微微晃动','我们嘴里模仿车轮滚动的声音'], '部分未落实：写画窗户与水果车厢，未明确分别画虚构乘客。家庭雨天纸盒游戏目标仍成立，不以原卡缺项当现实矛盾。'),
60: ('accept', '地图、旅行箱说话清楚构成童话；纸面线条与真实海浪已区分，返家仍纸地图。主人取出/收放位置可有日常省略，未把幻想当真实导航知识。', ['主人拿出一张干燥的木板','它终于看见真正的海浪怎样起伏','地图依旧平整地躺在桌上','纸上的波浪线没有动'], '干燥桌改为干燥木板，是局部承托场景变体；实际正文不宜配要求海边一定摊在桌上的精确query。'),
62: ('accept', '称呼风哥哥已改为云朵，风托云、我剪乱毛、风理纤维、我抽丝带、修口袋到送出，人物受事清楚。天空裁缝铺的缝拉链头不拿来讲真实拉链结构；彩虹丝带是幻想，不是现实彩虹成因。', ['别动，云朵','风哥哥立刻配合着','轻轻从云朵口袋里抽了出来','一针一线地把缺口缝合好'], '未按全部细节：取丝带由我完成，且写缝合缺口，没有明确云自己取出后把拉链合好。列源卡部分符合，不能声称所有原卡步骤严格实现。'),
63: ('accept', '筷筒内并排立着与一对两根已修，时间地图、温度为旧物感受，不声称神奇材质功效。筷子两头都深色是这副筷的虚构使用痕迹，不强行限定只有一端可深。未来打算与已发生分清。', ['它们并排立着，长短分毫不差，像一对沉默的兄弟','它们没有神奇的魔法','明天晚饭，我打算'], '未明确分开晾干再收；刚洗过不等于必然湿着收。此为原卡动作缺项，不据此硬判卫生危害。'),
64: ('minor_revision', '已把并肩却隔江改为共同隔江望灯，空间问题修复。仍有同一触摸时刻把栏杆称作冰凉又称留有白日余温的感官措辞自抵，需局部择一/说清相对温感；不升级成物理不可能或整篇事实失败。其余护栏候船、灯声远近及停靠连续。', ['我和爸爸并肩站着，隔着宽阔的江面望向那些灯火','我伸手摸了摸冰凉的栏杆，上面还残留着白日里的余温'], '护栏内等候、近岸到对岸与船近顺序符合；没有试深水或编潮汐。'),
65: ('accept', '无据贴手掌用途已删为弧度观察，手指拨弓毛改为检查及不触毛提示；粉尘观察和教师熟悉重量不再给油脂声学因果。掌心观察→老师拿起→演奏连贯，收回手可为收回靠近/观看姿势，不能当物品瞬移。仍保留拟人与声音比喻。', ['弓杆带着一道微微的弧度','提醒我不要用手触碰弓毛','一点极细的白色粉尘扬起','我熟悉它的重量，拉起来就觉得顺手'], '源卡核心符合。尾部“金属箍”命名较泛，未提供图像不能确定指ferrule，亦不声称专家鉴定正确；可选改为尾端调节部位以降歧义，非本次硬错。'),
67: ('accept', '剪刀比喻句法已修。教练观察漏动作、拆口令、演示、重试，结尾明确非一次刻骨，人物认真通过动作呈现。开头向左转是当下口令，可承接此前长指令，不凭开场未抄整句判矛盾。', ['像用一把大剪刀剪断了多余的废话','第一次，我又慢了半拍','不是练一次就能刻进骨子里的'], '简单练习核心符合。具体“向左看/转脚跟”不作为标准军事队列动作教学认证；本次不据专业未核细节硬判。'),
69: ('accept', '现在明确点开回放再从耳机听到录下声音；保留前询问并得到家人同意。暂停录制不等于删除已录声音；爸爸已经在场与明日播放生日礼物不矛盾。删键犹豫可发生数次，不因段间再次松手就判手一直悬空。', ['我先点开回放','没有按下删除键','得到同意后，保存好这段录音','准备明天早上播放给爸爸听'], '原卡回放/征同意/选择缘由均落实，没有技术上不可剪的假借口。'),
71: ('accept', '删额外姓名及鞋色决定影浓淡的写法，改成移动/停留和观看感受；让婴儿车、继续通道前行安全。光呼吸伸缩、羽毛河流均为比喻；未补古物年代或玻璃材料。', ['侧身让开一位推着婴儿车的阿姨','有人轻快地走过，影子像羽毛掠过水面','刚才停住的那片光已经挪开了一点'], '源卡光落地/凳/墙角与鞋影经过均有正文支持。'),
76: ('accept', '招呼对象从哥哥改弟弟，家庭称谓一致；妈妈初学、请慢、再试、学会放慢邀弟弟连续。手中饼干可日常放下，不要求每个放下都明写才可拍手。数学题仅比喻认真拆节拍，不变成做题家庭情节。', ['儿子，你慢一点，我再试试','来，弟弟，快来跟妈妈一起拍！','妈妈此刻也像个初学游戏的孩子一样'], '由妈妈直接招呼弟弟，而非明确由我带弟弟入局；源卡加入方式部分变体。'),
78: ('accept', '已明写师傅交还剪刀、回到家才看爸爸剪纸；结尾听院外磨刀声远去，合理表示师傅继续流动服务/离开，未把已回家叙述者硬搬回现场。检查及两米远观察，无孩子试刃；再推两遍是当下师傅话语，不作通用磨刀秘诀。', ['师傅检查好剪刀，把它交还给爸爸','回到家，我看见爸爸剪纸的动作轻快了许多','院外那阵磨刀声已经远了','爸爸把剪好的燕子摊在桌上'], '安全观察、师傅停检、返家剪纸结果均符合。'),
79: ('accept', '起初两人，后同学进场，消除了全程只有两人与后文同学并存的歧义；末排往前看更清楚。椅子承载歌声掌声的舞台是拟人化礼堂感受，不是物理机关；老师提示坐好可指坐姿。', ['起初只有我们两人的脚步声','站在最后一排往前看','又有几个同学走进礼堂','老师拍了拍我的肩膀，示意我坐好'], '末排远望→倒数二排坐看、工作灯和脚步声符合；工作人员调试只是可见场景，没有编结构或让孩子动设备。'),
80: ('accept', '照片只拍树的设定已统一，细芽放在眼前真实枝条，删陌生背影及未知精确长度。家人约五年前与待核时间相容，没有私自宣布2019确时；记录而非追认已知。阳台栏杆处未写探出或攀爬，不以踮脚一词就硬判危险动作。', ['我指着眼前枝条上新冒出的细芽问','照片里只有树木','家人估计约五年前拍摄，具体时间待核'], '新枝/花盆和询问家人符合；未明说旧照片与现在必为完全同一机位，按原卡严格机位要求应另确认，不能替正文补精确机位。'),
82: ('accept', '删留白必然优于满画的二选一判断及生活万能训诫，保具体两画差异和这次想画飞起来的自主选择。舅妈未直接擦，我自己擦，施事明确；呼吸/天空/阳光是审美比喻，不判空气必须进画纸。', ['她没有伸手去擦掉','我这次更想画出它飞起来的样子','这一次，你想让大家先看到什么？','我拿起橡皮'], '另纸同物小图、比较后自主布局符合。不以“墨迹”泛称所有线条就确定原作必须不可擦的钢笔材料。'),
84: ('accept', '指尖沾折痕已改实际纸鸟，团平纸改一张；倒放反关节改运动顺序陌生，重看正片后再次倒放并计划再看同段，时间线清楚。那张彩纸可指同一纸鸟所用纸，未明确把成品瞬移展开；不强判物品矛盾。', ['手边还放着刚才折好的纸鸟','原先伸开的手指先合拢','纸鸟在倒放画面里再次变回彩纸','时间并没有倒流'], '倒放→正片比对动作→再观察符合；最关键受力点是此学生观看发现的表述，非独立折纸力学教材结论。'),
85: ('accept', '删姓名、发光黑屏和争吵证据式收尾，补回台词及第二回放。复盘段的舞台动作可读作回忆录像内容，重新回厅为重新排练，不必推成两人同一刻又在手机前又在表演。虚构杯子始终声明，不捏成真实烫伤/洒水。', ['我们正对着手机屏幕复盘原创短剧','只有手里那只并不存在的瓷杯','我们把台词加了回来','看完第二段回放，我们都点了点头'], '无台词动作→回放讨论→留停顿→加回台词已落实。'),
89: ('accept', '专名盘金、针针扎透/平针/金属特有涩感已降为可观察轮廓、堆叠、背面针脚和触感。翻看→放回衬布闭合，无假年代传承；上周后台为虚构自身记忆，不证明此绣片特定年代。衣服呼吸与残余温度为文学感受。', ['金色的丝线随着花瓣绕出弯弯的轮廓','可以看见细密的针脚和一些细小的线头','我把绣片重新放回衬布中央','下次看戏服，我也想留意'], '正反两面、放回衬布及用途联想符合；未声称我已会刺绣。不将“这些看不见的针脚”判成背面不能看，是指正面遮住的针脚。'),
91: ('minor_revision', '外婆称谓已修，剪留活动消息再垫桌做手工、引出谈话，删报纸消除颤抖的无据机制。仍有“连照片都洗得不知去向”结果补语搭配破损，需明确是洗出的旧照片后来不知放哪，不是冲洗令去向不明。末段安静可为交谈之后停顿，不因上一段讲故事就硬判全程有声/无声矛盾。', ['连照片都洗得不知去向','外婆，这块留着吧','她一边折纸，一边又讲起那次百家宴','我们谁也没说话'], '活动为虚构社区消息，不当真实新闻。打算放作文集却暂存铅笔盒可成立。开头仍写一半供大扫除，后文已净桌做手工，属用途计划转变/细节未全交代，不是确定状态错误。'),
92: ('accept', '新增可见的听众摇头→本人挪半步，真实支持按反馈调站位；并非原地站着被结尾总结为调整。猫/狮描写声音强弱，不明说换身份演多个角色。听者侧面、下一次第一排，为测试视点与声音的顺序。', ['我摇摇头，他便往中间挪了半步','他站在讲台中央','这次，你坐第一排，我要听听你的反应'], '独白试声与反馈调整站位符合；未让工具或技术声学替代实际交流。'),
93: ('accept', '去额外姓名及误称老师，改冒号后开引号，当前称呼同学、她、我一致，引用标点正确。准备十几次为此虚构同学的个体经历，非人人必须练十几次；横梁/桥梁/呼吸都是朗读比喻。', ['那位同学的声音','她指着其中一条长长的线说：“如果一直不停','她昨晚对着镜子练了十几遍'], '核心停顿/看听众/事后解释标记符合。“她笔下的故事”偏作者视角，可选改“她朗读的故事”以更贴角色；标记草稿纸也可称笔下，此处无确证是另一人物或真实作品作者，不升级硬身份错误。'),
96: ('accept', '按车票广播登车补齐离开方式，幻想四季共处车站与夏天场面可共存，不把冬天旁的白气/凉意硬判现实季节规律。先抱紧再抱起可为站起重新抱稳的连续动作，不制造重复箱子。', ['听见广播报出了自己的车次','走上了停在站台边的列车','下一站是春天，我得去把种子叫醒'], '冬天休息听夏天故事后按车次离开符合；水汽生命对话在魔法箱子的童话语境，不作现实降雨因果教学。'),
98: ('accept', '改掉邮差正捧同一贝壳而章鱼又攥着的明确并持歧义。后贝壳落沙地可为途中放下的常规省略；不要求每次放置都写。海底哼鸣/吹气、盐粒、眼湿均幻想人化，不当章鱼或海龟生理科普。', ['邮差把贝壳捧在手心','触手紧张地卷在身前','喉咙里发出清亮而温暖的哼鸣','那枚空贝壳静静地躺在沙地上'], '未硬变猜谜，说明意图后当面唱给朋友。怕忘歌词可为尝试填词后放弃，最终哼鸣无复杂歌词，与无字歌核心可相容。'),
100: ('accept', '量词修为一个，镜中画家只能看到正面是明确童话设定，不作镜面科学错误。坦承不能直接看后背→小纸人描述→借述作不完全准确画→感谢的链条完整，没有自称看见未知。', ['我明明想画我的后背','借着小纸人的描述','这幅并不完全准确却充满趣味的背影画','要不是你从侧面帮我‘看’'], '源卡借助他人描述并承认不完全准确符合；小纸人举衣领/袖口/裤脚为侧面观察例，无需全身后背每一点都明写。'),
}

assert sha(SRC.read_bytes())==EXPECTED and sha(RAW.read_bytes())==RAW_SHA
edits=[json.loads(x) for x in SRC.read_text(encoding='utf-8').splitlines()]
sources={r['sequence']:r for r in map(json.loads,RAW.read_text(encoding='utf-8').splitlines())}
assert len(edits)==len(NOTES)==25 and {x['sequence'] for x in edits}==set(NOTES)
receipts=[]
for e in edits:
    s=sources[e['sequence']]; job=s['job']; original=e['source_body_raw']; current=original
    assert e['parent_document_id']==job['metadata']['original_work_id']
    assert e['grade']==job['metadata']['grade'] and e['genre']==job['metadata']['genre']
    assert e['artifact_scope']==job['metadata']['artifact_scope']
    assert e['source_card']==job['metadata']['content_brief']
    assert original==s['body_raw']==s['raw']['raw_text']
    assert sha(original.encode())==e['source_body_sha256']==s['body_raw_sha256']
    assert objsha(job)==s['raw']['job_sha256']
    assert objsha({'system':job['system'],'prompt':job['prompt']})==s['raw']['input_sha256']
    traces=[]
    for op in e['operations']:
        assert sha(current.encode())==op['before_sha256']
        assert current.count(op['old'])==op['count']
        current=current.replace(op['old'],op['new'])
        assert sha(current.encode())==op['after_sha256']
        traces.append({'before_sha256':op['before_sha256'],'after_sha256':op['after_sha256'],'literal_match_count':op['count'],'replay_pass':True})
    assert current==e['body_raw'] and sha(current.encode())==e['body_raw_sha256']
    verdict,analysis,quotes,card=NOTES[e['sequence']]
    assert all(q in current for q in quotes)
    assert not any(t in current for t in ['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'])
    assert '\r' not in current
    issues=[]
    if e['sequence']==64:
        issues=[{'kind':'sensory_wording_consistency','severity':'minor','quote':'我伸手摸了摸冰凉的栏杆，上面还残留着白日里的余温。','reason':'同一触摸观察中冰凉和残余温感未分清，措辞自抵；不是宣布热物理不可能。','suggestion_only_not_applied':'我伸手摸了摸栏杆，上面还残留着白日里的余温。'}]
    if e['sequence']==91:
        issues=[{'kind':'broken_result_complement','severity':'minor','quote':'连照片都洗得不知去向','reason':'洗得与不知去向的结果关系搭配破损。','suggestion_only_not_applied':'连当时洗出的照片也不知放到哪儿了'}]
    receipts.append({'sequence':e['sequence'],'parent_document_id':e['parent_document_id'],'title':e['title'],'grade':e['grade'],'genre':e['genre'],'artifact_scope':e['artifact_scope'],'reviewer':'legacy_review AI, independent of root editorial author; not human expert','reviewed_at':datetime.now().astimezone().isoformat(),'review_mode':'complete original + edited + source card + source job + literal operations; independent content judgment','root_original_verdict_not_used_as_evidence':True,'source_candidate_file':str(SRC.relative_to(ROOT)),'source_candidate_file_sha256':EXPECTED,'source_candidate_row_sha256':objsha(e),'source_input_file':str(RAW.relative_to(ROOT)),'source_input_sha256':RAW_SHA,'source_input_row_sha256':objsha(s),'source_job_sha256':objsha(job),'source_model_input_sha256':s['raw']['input_sha256'],'source_raw_record_sha256':objsha(s['raw']),'source_original_body_sha256':e['source_body_sha256'],'reviewed_edited_body_sha256':e['body_raw_sha256'],'source_job':job,'source_raw_record':s['raw'],'original_body':original,'reviewed_edited_body':current,'operations':e['operations'],'operation_replay':traces,'all_operations_replayed':True,'original_and_edited_fulltext_read':True,'paragraphs_read':{'original':len(original.split('\n\n')),'edited':len(current.split('\n\n'))},'edited_content_verdict':verdict,'reason':analysis,'literal_evidence':[{'quote':q,'start':current.index(q),'end':current.index(q)+len(q)} for q in quotes],'issues':issues,'source_card_compliance_note':card,'source_card_all_details_pass':False if e['sequence'] in (51,57,60,62,63,76,80) else None,'review_dimensions':{'grade_reader_target_suitable':True,'actual_genre_suitable':True,'actual_scope_complete':True,'role_and_pronoun_clear':True,'material_location_and_holders_coherent':True,'actions_and_causality_coherent':True,'no_established_unsupported_science_or_real_person_claim':True,'safe_age_appropriate':True,'ending_complete_no_substantive_repetition':True,'wording_consistent':verdict=='accept','format_pass':True},'literary_and_routine_omission_not_hard_science_error':True,'formal_export_not_performed':True,'this_reviewer_edited_candidate':False,'independent_semantic_review_pass':verdict=='accept','training_ready':False,'deployment':False,'new_independent_work_count':0})

with (OUT/'reviews.actual25.jsonl').open('x',encoding='utf-8',newline='\n') as f:
    for r in receipts:f.write(canon(r)+'\n')
with (OUT/'needs-local-fix.actual2.jsonl').open('x',encoding='utf-8',newline='\n') as f:
    for r in receipts:
        if r['issues']:f.write(canon({k:r[k] for k in ('sequence','parent_document_id','reviewed_edited_body_sha256','edited_content_verdict','issues','training_ready')})+'\n')
correction={'parent_document_id':'body-v9-plain-0047','prior_receipt_sha256':'d76884a198b31c947bbbfb0c90d134840c247c929bc51366da322b76d8e2579f','correction_scope':'source-card sequence commentary only; semantic accept unchanged','source_quote':'“老师，教室里怎么就我们三个呀？”','reason':'第一句已构成提问，其后影偶转身。先前仅把后段累吗看作提问，源卡顺序偏离判断依据不足，撤回该附注；冻结旧收据未覆盖。','source_original_body_sha256':sources[53]['body_raw_sha256'],'training_ready':False}
with (OUT/'prior53-card-note-correction.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(correction,ensure_ascii=False,indent=2)+'\n')
manifest={'input_sha256':EXPECTED,'original_input_sha256':RAW_SHA,'reviewed_edited_parents':25,'counts':dict(collections.Counter(r['edited_content_verdict'] for r in receipts)),'minor_sequences':[r['sequence'] for r in receipts if r['issues']],'operations_verified':sum(len(e['operations']) for e in edits),'source_job_and_body_hashes_verified':True,'all_fulltext_read':True,'all_quotes_literal_checked':True,'reviewer_is_editor':False,'receipt_sha256':sha((OUT/'reviews.actual25.jsonl').read_bytes()),'new_independent_work_count':0,'training_ready':False,'deployment':False}
with (OUT/'manifest.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(manifest,ensure_ascii=False))
