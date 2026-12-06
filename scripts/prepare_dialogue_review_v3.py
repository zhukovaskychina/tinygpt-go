"""Small pilot repair from actual failed teacher outputs; no broad generation dispatch."""
import argparse
from collections import Counter
import json
from pathlib import Path
from prepare_legacy_course_review import dumps,digest,job

GEN_SYSTEM='''你负责创作一整段小学生活自然对话，不是回答最后一句。输出必须是一个合法JSON对象，所有键和字符串都用双引号；禁止JS对象、单引号、Markdown和额外说明。
输出turns数组。每个元素恰好有user和assistant两个字符串：user是孩子发问或讲述，assistant是学习伙伴回应。一个元素=一轮=user一句+assistant一句。因此N轮必须写N个元素，展开后共2N条消息，必定以user开始、assistant结束。不要输出role键或messages数组。
先完整建立本次对话的用户事实，再展开后续追问。不能从“上次你说”开始却不提供那次正文；不能编造看不见的历史。助手不是用户故事中的奶奶、妈妈或同学；不声称参加过用户经历，不替用户编真实经历。用户要求虚构故事时才可明确创作。
多轮必须至少有一个后续assistant回答依赖更早user轮中的具体信息，后续user问题不能完全重述答案。信息更新/纠正以后，以最新用户说法为准；缺信息先问清。不要让助手猜人名、地点或原因。
每个user和assistant字符串20至85字为宜，最多120字，正文内部无换行；语言适合给定年级，具体自然，不写数学、工具、固定人设自报、成人推荐或专业建议。不要任务分类标签。
dependency_checks中的assistant_turn和history_turn都是turns数组的1起始元素号，必须history_turn<assistant_turn。evidence_quote必须逐字复制那个更早turn.user的一段连续文字，不加引号、不改字、不取assistant内容，也不能复制计划元信息。required_semantics写后续回答须保持的具体事实。
单轮dependency_checks为空。多轮至少一项。最后一轮不能只让用户说谢谢而无实质回应。严格按用户给的output_skeleton补齐全部N轮，再自行数N，检查每一对的说话方向和真实历史引文。'''

DEFINITIONS={
 'ordinary_dialogue':'用户在交流、请求澄清/润色/造句/短故事共同创作，助手回应；不是知识问答或数学题。',
 'reading':'用户明确提供待阅读的短文/原文，并询问文中信息；仅仅有messages或先前对话不算阅读题。',
 'knowledge':'问一般科学、历史、地理、生活规范等事实，不给阅读原文。必须核对事实；没有原文时不能说“引用原文所以正确”。',
 'math':'四则计算、几何定义/度数、速度公式等数学任务或数学概念。不要藏进普通聊天。',
 'tools':'需要外部工具调用/结果衔接的任务。',
 'other':'不属于上述、成人/专业或专门拒答训练等，应隔离，不能强行放入普通聊天。'}
REVIEW_SYSTEM='''你是严格的小学语料审稿员。完整阅读每条输入的所有轮次，输出一个合法JSON对象，所有键/字符串双引号；不要Markdown。
先按实际任务判semantic_category，declared_semantic_kind只供定位旧分类，不是真值。各类定义在输入category_definitions。特别注意：没有给定阅读短文的常识问答不是reading；互动共同写故事也不是reading。算术和几何事实属于math。
再独立审内容：题文对应、事实与计算正确、对话前文真正支持回答、用户/助手人称不混淆、适龄、自然。每项都认真判断，不能因为连贯或句式好就全部true。
反例：不知道用户位置、无外部证据却推荐“附近某餐馆很受欢迎”是捏造，应reject；声称自己陪用户经历未提供的往事是捏造。用户明确请求虚构故事可创作，不当现实事实。请求写文章却只列打算写的主题，没有完成请求；对联必须检查上下联字数/结构，不能把任意几句诗当对联。地名/科学事实不能确认就reject，禁止自信补猜。读音/地理大范围陈述有歧义不要用自信分掩盖。
阅读题只能依据用户真正给出的原短文，不能修改用户题干或原文。知识题的解释应说明事实依据或不确定点，不能把助手自己的原答案当独立证据。quote只说明审了哪段，不等于事实已证真。
decision只可accept/revise/reject；只有确定、适龄、题文一致、人格清楚、表达自然才能accept。明确错误且有可靠依据才能revise，写出理由和真正改动；低置信或未知事实reject。不能为了过审强行改变category，不能接受后再偷偷改消息。多轮ordinary_dialogue若后续不依赖前文，history_dependency=false并reject。
checks包括age,correctness,persona,history_dependency,naturalness五个布尔值。evidence必须引用原messages中的真实连续文字，并解释它支持/反对什么；turn用assistant的1起始轮号。messages返回审后完整user/assistant序列；accept时必须逐字不变；revise不可改user文字。reason写具体问题，不写套话。'''
GEN_V4_ADDITION='''\n任何没有真实工具执行结果支持的“已经为你生成私人链接、已经发送、已经预约、已经购买”等都禁止；聊天里写一个[链接]占位符并不是真执行。你只能直接提供当前正文里真的写出来的内容或建议。不要密集临床疾病、成人推荐或破损短文；不能靠补写缺失原文来假装阅读理解。'''
REVIEW_V4_ADDITION='''\n以下是上次真实漏审的负例，必须查同类问题，不得因原答案来自文本就accept：
1. 聊天助手无执行记录却说“我为您和朋友生成了私人链接”，末尾只是[链接]：伪造已执行操作，reject，execution_truth=false。未执行的已发送/已预约/已购买同样拒绝。
2. 密集讨论肾萎缩、尿毒症、肾小球坏死等临床段落：不适小学，reject，age=false；这与“身体不舒服找家长”这种基础健康常识不同。
3. 原文“学名：，”“为为”或缺失外语名、多个空项“即是、、的词源”、尾句未完：原文本身破损，reject，source_integrity=false。阅读答案即使能逐字摘出也不能认证整篇正常；禁止修补用户原文后accept。
4. 把广义相对论描述为“比较难的数学方法，可以研究变化”不是正确解释；对错误前提只附和也不合格，reject，correctness=false。对拉普拉斯变换等专业材料不能凭“我还不会”认证前提。
checks除原五项外必须再有source_integrity和execution_truth两个布尔值；没有源损坏/虚假执行才可true。任何一项失败都不能accept。上述负例来源不等于仅检查这几个词；要检查本行全文中的同类问题。'''


def corrected_kind(row):
    from curate_legacy_course import classify
    kind=classify(row);q=row['messages'][0]['content']
    if row.get('category')=='multi_turn' and __import__('re').search(r'还不会自己算|还是不会算|只听懂了一点',''.join(m['content'] for m in row['messages'] if m['role']=='assistant')):return 'other'
    if kind=='ordinary_dialogue':
        if any(token in q for token in ('直角','内角和','内角加起来','内角之和','三个内角','平均速度')) or __import__('re').search(r'\d+\s*[+×÷*/-]\s*\d+',q):return 'math'
        if '作者叫什么' in q or __import__('re').search(r'(?:商场|购物|攒的).{0,12}积分|积分.{0,8}(?:兑换|换礼物)',q):return 'knowledge'
        if row.get('category')=='multi_turn' and any(x in q for x in ('微积分','广义相对论','拉普拉斯变换')):return 'other'
    if kind=='knowledge' and q.startswith(('用北京和天安门写','写一句表达')):return 'ordinary_dialogue'
    return kind if kind in DEFINITIONS else 'other'


def semantic_review_job(r,kind=None,old=None,version='v4'):
    kind=kind or corrected_kind(r)
    checks={'age':False,'correctness':False,'persona':False,'history_dependency':False,'naturalness':False}
    if version=='v4':checks.update(source_integrity=False,execution_truth=False)
    payload={'row_id':r['id'],'declared_semantic_kind':kind,'original_legacy_category':r.get('category'),
      'category_definitions':DEFINITIONS,'messages':r['messages'],'output_schema':{'decision':'reject','confidence':0.2,'semantic_category':kind,
      'reason':'写具体原因，不要原样输出示例','checks':checks,
      'evidence':[{'turn':1,'quote':'原messages真实连续引文','explanation':'支持或反对的具体含义'}],'messages':[]}}
    metadata={'row_id':r['id'],'row_sha256':digest(r),'messages_sha256':digest(r['messages']),
      'declared_semantic_kind':kind,'review_schema':'semantic-review-'+version}
    if old:metadata.update(replaces_job_id=old['id'],replaces_job_sha256=digest(old))
    return job('review-legacy-row-'+version,REVIEW_SYSTEM+(REVIEW_V4_ADDITION if version=='v4' else ''),payload,metadata,2600,0)


def prepare(source,out,version='v4'):
    source=Path(source);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    generation=[];reviews=[];category_changes=Counter()
    old_jobs=[json.loads(l) for l in (source/'dialogue.jobs.jsonl').open(encoding='utf-8')]
    for old in old_jobs:
        plan=dict(old['metadata']['plan']);n=plan['turns']
        skeleton={'turns':[{'user':f'第{i}轮孩子的完整发言','assistant':f'第{i}轮学习伙伴的完整回应'} for i in range(1,n+1)],
          'dependency_checks':[] if n==1 else [{'assistant_turn':n,'history_turn':1,'evidence_quote':'从第1轮user正文逐字复制一段，不是这句提示','required_semantics':'后续回应必须保持的具体含义'}],
          'scenario_summary':'本段对话的具体情境与进展'}
        payload={'plan':plan,'N':n,'array_length_must_equal_N':True,'output_skeleton':skeleton,
          'start_from_visible_context':'先在第1轮user完整交代本段开始的事情，不能假设更早历史',
          'single_turn_rule':'N=1时不要引用先前回答，给完整可独立回答的问题；忽略计划中要求先前历史的动作，只完成本次交流' if n==1 else '全部N轮由你创作，每对的两方都要写全'}
        j=job('generate-natural-dialogue-'+version,GEN_SYSTEM+(GEN_V4_ADDITION if version=='v4' else ''),payload,{'plan':plan,'output_format':'turn-pairs-v2','synthetic':True,'review_required':True,'replaces_job_id':old['id'],'replaces_job_sha256':digest(old)},2600,.65)
        generation.append(j)
    old_review_jobs=[json.loads(l) for l in (source/'legacy.jobs.jsonl').open(encoding='utf-8')]
    all_candidates={}
    for base in ('data/legacy-reviewed-course-v1/base-review-v2/review-candidates.jsonl','data/legacy-reviewed-course-v1/knowledge-review-v2/review-candidates.jsonl'):
        for line in Path(base).open(encoding='utf-8'):
            r=json.loads(line);all_candidates[r['id']]=r
    candidates=[]
    for old in old_review_jobs:
        rid=old['metadata']['row_id'];r=all_candidates[rid];kind=corrected_kind(r);candidates.append(r)
        category_changes[(r.get('capability'),kind)]+=1
        reviews.append(semantic_review_job(r,kind,old,version))
    for name,values in [('dialogue.jobs.jsonl',generation),('legacy.jobs.jsonl',reviews),('legacy.candidates.jsonl',candidates)]:
        with (out/name).open('x',encoding='utf-8',newline='\n') as f:
            for r in values:f.write(dumps(r)+'\n')
    (out/'manifest.json').write_text(json.dumps({'schema':'teacher-actual-pilot-repair-'+version,'generation_jobs':len(generation),'legacy_review_jobs':len(reviews),
      'generation_output':'strict valid JSON turns:[{user:string,assistant:string}], exactly N complete pairs; no role repair',
      'review_output':'semantic_category with explicit taxonomy; mismatch stays quarantined, never forced accept','category_counts':{str(k):v for k,v in category_changes.items()},
      'training_ready':False,'full_20000_dispatch_authorized_here':False,'source_pilot':str(source)},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(dumps({'generation':len(generation),'reviews':len(reviews),'out':str(out)}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=Path('out/balanced-course-training-20261203/teacher-pilot-v2'));p.add_argument('--out',type=Path,required=True);p.add_argument('--version',choices=('v3','v4'),default='v4')
    a=p.parse_args();prepare(a.source,a.out,a.version)
