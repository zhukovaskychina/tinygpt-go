"""Record root's actual full-text reading; never infer approval from length."""
import collections
import hashlib
import json
from pathlib import Path

src = Path('data/balanced-writing-v1/body-batch-v9/first100-full-review-input-v1/all100.full-review.input.jsonl')
dst = Path('data/balanced-writing-v1/body-batch-v9/last50-root-independent-v1/original-reviews.sequence076-100.jsonl')
judgments = {
76: ('edit_required', '妈妈招呼弟弟却叫哥哥，称呼应改弟弟；删除结尾凭空把妈妈概括成一直嫌麻烦的贬抑旧人设。饼干放下等常规省略不作矛盾。'),
77: ('rewrite_quarantine', '原卡明确不编未知构造，正文却断言枣木、方块两面、固定轴咬合及31到1组合；又混用一月/腊月与公历31日/初一。不能用局部字词修补后声称状物知识合格。'),
78: ('edit_required', '两处ASCII闭引号需规范，补一句磨完交还/回家再剪以清楚衔接；末段把爸爸剪不动归因笨拙无依据，收回具体观察。师傅未逐步交代交接不等于工具凭空出现。'),
79: ('edit_required', '最后一排往上看椅背应为往前看；只有两人后同学出现可正常随后到场，补来人衔接即可，不判空间物理错误。椅背如波浪是比喻。'),
80: ('edit_required', '原先照片只有树且光秃，后说照片边缘新芽、模糊背影互冲；原卡时间不确定，后突然确填2019年与未量一米二，删除伪精确，明确估计待核。'),
81: ('accept_original_candidate', '闻香入门、摆碟、家庭旧口味谈话闭合；红薯加蜜汁及家人回忆属虚构故事细节，不当真实营养或贫困史断言。塑料袋声在开门前可听见。'),
82: ('edit_required', '主体示范/选择清楚，但强迫二选一拼命挣扎或自由飞翔把留白多少概括成优劣，与原卡不作普遍标准相冲。改成这次想突出什么，保留本幅画的主观感受。'),
83: ('accept_original_candidate', '沿公共步道远近观察、砖门与花圃对照闭合，未入封闭处；爸爸后妈妈发言可同伴同行省略，不判角色凭空切换。未展示展厅用途属原卡覆盖不足，最终问题不声称写了内部展览。'),
84: ('edit_required', '倒放只逆序动作，不能把关节反向弯曲写成实见生理变化；平整彩纸又称纸团及已经正看原片后结尾下次才正看需统一。保留陌生感与动作比较，不当剪辑操作教程。'),
85: ('edit_required', '虚构排练有效，但无必要额外姓名、结尾不需要争吵的证据系负面指令串入正文，末尾把所有分歧都化掉夸大。改同学/具体加回台词与停顿效果。虚构杯子的水花是比喻。'),
86: ('rewrite_quarantine', '把比赛已经结束仍必须回中说成规矩，训练又接住/捡球/手腕抖球混成击拍过程，且双脚并拢固定点成为泛化动作教材。动作与规则核心需重写，不冒充准确体育知识。'),
87: ('accept_original_candidate', '试音、再次确认、开场退幕后完整；设备与唱词是虚构校园舞台设定，不因未给音响型号或手部每步动作即判错误。艺术夸张保留。'),
88: ('accept_original_candidate', '筛种、保留观察、不许诺全发芽的主体闭合；给外观差种子另做观察不与挑好种播种必然矛盾。没有发芽率数字或把外观当全能保证；文学比喻不作农艺实验认证。'),
89: ('edit_required', '描摹正反面可保留，但无给定依据指定盘金绣法、全部平针及每针穿透机理，属于额外技术断言，改为观察到的线与针脚，末尾体验不虚构下一课必做针线。不是判定所有盘金说法必错。'),
90: ('accept_original_candidate', '拆机芯空表壳、家人解释、留纪念一致，时间心脏等是比喻，无空壳走时错误。奶奶别碰而递到面前可指空槽，普通叙事并非禁止持物。'),
91: ('edit_required', '称外婆却叫妈明确角色错；已剪下新闻后剩余印字排列不会变松，抹布不滑/手不颤与垫纸缺乏清楚关联，改回垫桌做手工与保存剪报。虚构活动可留，不冒称真实新闻。'),
92: ('edit_required', '同桌是表演者，开头要求听众再往左不清楚谁在调站位；调整成他根据我的听感自己挪动；大声地鼓掌表达拗口可改用力鼓掌。保留一次排练，不把表演中的变调等同扮多角色。'),
93: ('edit_required', '同学向我解释却称老师明确身份串位；去额外姓名并改称呼，其他停顿与比喻可保留，不把叙事手指摩挲判成物理不可能。'),
94: ('accept_original_candidate', '把皱纸想象成山、教师伴手观察完整；风吹成山是面对纸山的想象性讲述，不当真实纸褶物理成因。展开动作可合理省略，不强加闭世界状态规则。'),
95: ('accept_original_candidate', '风入句休息是明确童话，读完段落闭合，不将风/墨拟人当实物定律；橡皮与墨可来自不同书写工具，不凭未明每支笔便判冲突。'),
96: ('edit_required', '四季同站与冬天带清凉是明示幻想，不判夏冬同处违自然；规范开头闭引号，补按车次离开而非化透明随即消失，以匹配原卡，不宣称改变真实季节。'),
97: ('accept_original_candidate', '晚霞读旧信后按眼前云层画新信，结尾投递闭合。开始把自己放信箱属拟人童话，不硬套实体困在箱内不能继续画画。'),
98: ('edit_required', '邮差已捧贝壳，赶来的小章鱼又紧攥同一贝壳，需补接回或只写触手；最终空壳放沙地可省略正常放置。海底哼唱/盐粒为童话，不当水下生理事实。'),
99: ('edit_required', '正文改成蓝猫故事而非原卡散步收鞋，原任务未通过；可明确另题重审，保留猫与作者回家，不再硬称完成散步收鞋。归还盒后又递回卡片模糊借还规则，删再次借出。'),
100: ('edit_required', '一张小纸人量词不当改一个；镜中画家固定看正面是明确童话设定，不作镜面光学知识题。后背画不完全准确且谢协助，主体可保留。'),
}
rows = [json.loads(x) for x in src.read_text(encoding='utf-8').splitlines()]
out = []
for r in rows[75:100]:
    seq = r['sequence']; decision, reason = judgments[seq]; m = r['job']['metadata']
    assert hashlib.sha256(r['body_raw'].encode()).hexdigest() == r['body_raw_sha256']
    out.append(dict(sequence=seq, parent_document_id=r['job']['id'], grade=m['grade'], genre=m['genre'], title=m['title'],
        body_raw=r['body_raw'], body_raw_sha256=r['body_raw_sha256'], source_raw_file_sha256=r['source_raw_file_sha256'],
        source_input_file_sha256=hashlib.sha256(src.read_bytes()).hexdigest(), job_sha256=r['raw']['job_sha256'],
        input_sha256=r['raw']['input_sha256'], decision=decision, reason=reason,
        source_card_all_details_pass=None, reviewer='root AI independent of Qwen prose generator',
        full_body_and_source_card_read=True, training_ready=False, independent_work_count_certified=False))
with dst.open('x', encoding='utf-8', newline='\n') as f:
    for r in out: f.write(json.dumps(r, ensure_ascii=False) + '\n')
print(json.dumps({'path':str(dst),'sha256':hashlib.sha256(dst.read_bytes()).hexdigest(),'counts':dict(collections.Counter(r['decision'] for r in out))}, ensure_ascii=False))
