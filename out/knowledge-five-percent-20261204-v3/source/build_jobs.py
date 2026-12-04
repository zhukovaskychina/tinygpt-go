"""Freeze a grade/domain/topic/scenario/skill matrix, not name substitutions."""
import collections,json,math,random,sys
from pathlib import Path
from knowledge_checks import canonical,digest,question_key
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(REPO/'scripts'))
from course_row_contract import sha

CURRICULUM={
'语文理解':[
'词语在句子中的意思|把话说完整|问号与句号|事情先后顺序|礼貌请求|听懂简单指令|用词描述颜色形状|区分人物与动作|看文字描述找地点|表达真实需要',
'近义词的语境差别|反义关系与程度|逗号与停顿|句子中的时间词|转述别人的话|说明事情起因|把一件事说清楚|辨别人物心情的文字证据|数量词搭配|修改意思重复的句子',
'比喻中的相似点|区分事实与猜测|关键词与主要意思|段落中心句|观察描写顺序|因果与条件|尊重原意的概括|给简单说明补条件|理解通知的要素|口头表达有依据',
'词语感情色彩|人物语言与行动|关联词表达关系|段落之间的联系|区分理由与结论|对话中的指代|说明与描写的差别|引用信息要准确|根据语境理解多义词|不夸大原文信息',
'比喻与拟人的作用|比较两种说明方式|梳理事情经过|概括时保留关键信息|从细节推测但不武断|修改含糊的指代|有条理地介绍物品|辨别绝对化表达|事实与个人感受|给观点选择合适依据',
'区分观点事实与证据|说明文中的范围条件|辨别因果倒置|准确转述不同意见|根据对象调整表达|比较文本信息的一致性|辨别以偏概全|合理使用反例|推断与原文未说明|简洁准确地说明过程'],
'自然科学':[
'动物的基本需要|植物需要水和光|天气与四季变化|常见材料的软硬|物体的轻重与大小|光源与影子|声音来自振动|水的流动|观察与猜测的区别|保护观察中的小生命',
'种子发芽的条件|植物不同部位的作用|动物身体与环境|空气占据空间|水的三种常见状态|磁铁吸引部分材料|声音的高低与大小|透明与不透明材料|太阳照射与温暖|比较物体要保持条件',
'蒸发与温度通风|水中溶解与未溶解|影子的方向与光源|空气与风|土壤的组成|动物生长变化|植物生长的观察记录|摩擦与运动|简单测量的公平比较|材料性质与用途',
'水循环的基本过程|食物链与相互依赖|种子的传播方式|光沿直线传播的常见现象|声音传播需要介质|简单电路的闭合|导体与绝缘体的用途|热传递的常见现象|地形与流水作用|控制变量比较实验',
'蒸发凝结与小水滴|植物制造养分与光|生态系统中的生产者消费者|斜面与省力|杠杆的基本应用|浮沉与排开水|地球自转与昼夜|月球反射太阳光|分离混合物的方法|重复实验与证据',
'地球公转与四季条件|月相变化的观察|微小生物与环境|物理变化与产生新物质|能量转化的生活例子|生物适应与环境变化|简单机械的取舍|可再生与不可再生资源|实验结论适用条件|科学解释可被新证据修正'],
'生活常识':[
'按用途整理学习用品|出门前检查必要物品|借用东西先征求同意|洗手与保持清洁|节约用水的日常做法|衣物适应天气|认识常见公共标志|爱护图书|安静场所控制音量|遇到不会的事情求助可信成人',
'物品用完放回原处|按顺序完成家务|雨天准备与物品保护|区别自己的与借来的物品|不随意分享个人住址|合理安排作息与任务|使用工具前了解用途|公共场所排队|保持桌面通道整洁|按需要准备食物避免浪费',
'物品分类与检索|制订可执行的简单计划|记录物品归还时间|比较耐用与一次性物品|识别食品包装上的储存提示|常用物品的保存条件|户外活动关注环境变化|线上消息与事实核实|保护他人隐私|合理表达拒绝',
'计划遇到变化及时调整|合作家务与分工|按轻重缓急安排任务|看懂简单产品说明|判断信息是否足够作决定|记录支出与需要区别于想要|重复使用物品与维护|保持公共环境整洁|网络陌生请求谨慎核实|物品损坏后如实说明',
'比较方案的条件与代价|根据天气信息安排活动|合理使用公共资源|检查信息来源与发布时间|家庭整理的分类原则|消费时比较实际需要|储存材料注意防潮与通风|合作任务中及时反馈|误会发生时核对原话|生活判断避免单一原因',
'规划一项小活动的准备|评估计划中的不确定因素|合理分配时间与休息|理解商品说明的限制条件|区别广告表达与可核实事实|个人资料最少必要分享|节能行为与实际条件|长期使用物品的维护|综合信息作出有条件选择|发现信息错误及时更正'],
'社会与地理':[
'家庭学校与社区的关系|公共设施服务大家|常见职业的工作|遵守共同约定|辨认前后左右|认识地图是缩小的示意|尊重不同生活习惯|节日中的团聚与纪念|公共物品需要爱护|合作时轮流与倾听',
'社区不同场所的用途|劳动分工与相互帮助|方向参照要说清|辨认简单路线描述|山地平原与河流的外形|不同季节生活安排|规则帮助公平参与|友善沟通与尊重差异|公共场所的共同责任|传统习俗存在地区差异',
'地图图例与方向标志|道路路线与地标|城乡生活的相同与不同|地形影响出行方式|家乡环境与生活联系|公共服务中的协作|职业不同但都需尊重|约定变化需要告知|自然景观与人工设施|文化活动中的礼貌与秩序',
'地图表达有选择与简化|河流山地与聚落|气候与天气的区别|生产生活依赖多种劳动|公共设施维护与责任|文化习俗的共同点和差异|根据位置描述路线|生活资源从哪里来|合作中的规则与公平|地理判断需要地点条件',
'海陆位置与生活环境|地形对交通与生产的影响|气候资料与一次天气观察|城市乡村之间的联系|商品从生产到使用的环节|公共决策需要听取意见|文化遗产与日常保护|人口活动与环境影响|地图比例表达的含义|比较地区时避免刻板印象',
'地理环境与生活相互影响|不同地图服务不同目的|全球联系中的生产运输|资源分布与合理使用|自然条件与人的选择|文化交流中的尊重与理解|公共规则中的权利与责任|区分个别经历与群体结论|社会信息需要来源和条件|人与自然协调发展的例子']}
ANGLES=['询问一个明确的基础知识点及其适用条件','用一个简短例子解释概念，不强行编故事','比较两种常见对象或现象的明确区别','说明一种常见现象的基本原因，注意条件','询问一个日常做法的目的，区分事实与建议','从观察描述中说明一个有依据的结论','给一个词语或句式提供自然的具体用法','说明某种物品或方法的常见用途','用朴素语言回答一个为什么问题','指出理解这个知识点时需要注意的一项条件']
SCENES=['教室里的小组活动','校园花园的观察','家庭厨房中的日常观察','客厅整理物品','图书角的阅读与交流','社区中的步行见闻','公园里的观察','种植角的记录','参观小型展馆','雨后观察','整理个人物品','同学合作完成任务','家庭阅读与讨论','户外散步','手工制作活动','上学前的准备']
def main():
    ROOT.mkdir(exist_ok=True);inputs=ROOT/'inputs';inputs.mkdir(exist_ok=False)
    source=REPO/'out/course-quality-repair-20261204-v1/full-pass-v4/export';manifest=json.loads((source/'manifest.json').read_text(encoding='utf-8'));summary=json.loads((ROOT.parent/'course-quality-repair-20261204-v1/summary.json').read_text(encoding='utf-8'))
    knowledge=source/'knowledge.new.jsonl';existing=[]
    for line in knowledge.open(encoding='utf-8'):
        r=json.loads(line);existing.append({'question':question_key(r['messages'][0]['content']),'messages_sha256':digest(r['messages'])})
    (inputs/'existing-knowledge.json').write_text(canonical(existing)+'\n',encoding='utf-8')
    held=REPO/'data/balanced-writing-v1/plan/forbidden_entities.json';(inputs/'forbidden-entities.json').write_bytes(held.read_bytes())
    buckets=collections.defaultdict(list);seed=20261204
    for domain,grades in CURRICULUM.items():
        for grade,topics in enumerate(grades,1):
            for topic_index,topic in enumerate(topics.split('|')):
                for case in range(160):
                    key=f'{grade}:{domain}';angle=ANGLES[case%10];scene=SCENES[(case//10+topic_index*3+grade)%len(SCENES)]
                    job={'id':f'knowledge5-g{grade}-{list(CURRICULUM).index(domain)}-{topic_index:02}-{case:02}','grade':grade,'domain':domain,'topic':topic,'angle':angle,'scene':scene,'parent':f'knowledge5-g{grade}-{domain}-{topic_index:02}'}
                    buckets[key].append(job)
    for key,jobs in buckets.items():random.Random(str(seed)+key).shuffle(jobs)
    jobs=[]
    for i in range(len(next(iter(buckets.values())))):
        for key in sorted(buckets):jobs.append(buckets[key][i])
    path=inputs/'jobs.jsonl';path.write_text(''.join(canonical(j)+'\n' for j in jobs),encoding='utf-8')
    config={'schema':'knowledge-five-percent-v1','base_manifest':str((source/'manifest.json').resolve()),'base_manifest_sha256':sha(source/'manifest.json'),'base_effective_content':summary['effective_content_characters'],'base_knowledge_effective_content':620762,'target_ratio':0.05,'minimum_new_content':math.ceil((summary['effective_content_characters']*.05-620762)/.95),'new_content_target':1800000,'bucket_content_target':75000,'buckets':24,'topics':240,'jobs':len(jobs),'seed':seed,'files':{p.name:{'sha256':sha(p),'bytes':p.stat().st_size} for p in inputs.iterdir()},'teacher_manifest_sha256':'45dcede59e01983eaaf809cf8a89ca6334c56920e03e8e31725af54ff2335113','synthetic':True,'independent_facts_certified':False,'training_ready':False,'deployment':False}
    (ROOT/'input-manifest.json').write_text(json.dumps(config,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical(config))
if __name__=='__main__':main()
