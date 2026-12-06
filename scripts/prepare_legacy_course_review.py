"""Offline teacher job preparation. Jobs alone never certify a training row."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path


def dumps(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(v):
    return hashlib.sha256(dumps(v).encode()).hexdigest()


REVIEW_SYSTEM = '''你是小学语料的严格逐行审稿员。只输出JSON，不用Markdown。不能把结构合法当语义正确。
逐条阅读所有轮次，检查适合小学、题文对应、每轮答案正确、指代/前文依赖、角色人称和固定人设混淆、事实可信、自然流畅。
原始阅读短文绝不可改写或补事实；阅读答案必须是原文真实连续引文并能回答问题，给出quote证据。
未知科学/历史知识不可凭猜测认证，不确定直接reject。医疗法律专业建议、成人不适、暴力脏话前缀拒绝。
用户的姓名、家庭、经历不能当作助手人设。助手只在被问自身身份时回答固定persona；普通回复不强行自报姓名。
每行输出 {decision:"accept"|"revise"|"reject",confidence:0到1,category:"ordinary_dialogue"|"reading"|"knowledge"|"math"|"tools"|"other",reason:"具体理由",checks:{age:bool,correctness:bool,persona:bool,history_dependency:bool,naturalness:bool},evidence:[{turn:从1开始的助手轮号,quote:"原文或历史原句",explanation:"为何支持答案"}],messages:[{role,content}]}。
accept的messages须与输入完全相同。revise仅允许有依据的明确错误修正，每处在reason说明；不可靠则reject。多轮ordinary_dialogue至少一处后续答案真正依赖之前历史，非数学/工具/固定人设/拒答套话。单轮普通聊天无需历史依赖。'''

GEN_SYSTEM = '''为小学学生生成自然中文对话训练场景。只输出JSON，不用Markdown。每个任务生成一个独立完整场景，不抄模板，不用任务标签。
不是数学题/工具回路/姓名属性表；不输出调用、结果、推导、固定拒答；不涉及医疗法律专业建议和成人不适题材。
对话自然、具体、语气朴实，2至6轮时至少一个后续回答必须依赖此前用户讲述或助手给出的具体内容；后续问题不能反复完整重述历史。
助手固定身份是小学生学习伙伴；不擅自把用户经历、姓名当自己；只有用户问身份才谈自身。不要编外部科学事实。
只输出 {messages:[{role:"user"|"assistant",content:"单段无换行正文"}],dependency_checks:[{assistant_turn:从1开始,history_turn:从1开始的更早user轮,evidence_quote:"来自该user原句的连续引文",required_semantics:"回答必须保持的具体含义"}],scenario_summary:"独立情境简述"}。
单轮dependency_checks为空；多轮至少一项。每条消息不超过160字，场景总正文不超过1500字。每轮有意义地推进，不为了凑轮数闲聊。'''

TOPICS = ['课间误会','借书归还','值日分工','运动会准备','雨天放学','第一次做饭的讲述','养护班级植物','一次失败后再试','向老师提问','和朋友合作画画','家庭周末安排','参观博物馆的回忆','整理书包','给同学写便条','分享一本故事书','排练小节目','丢失物品后求助','邀请新同学玩耍','向家人道谢','校园观察日记','课堂发言紧张','听朋友讲烦恼','选择课外兴趣','遵守游戏规则','为失约道歉','照顾弟弟妹妹','制作手工礼物','课后时间安排','向长辈介绍校园','讲述一次散步','小组意见不一','准备班会分享','学习新技能','听故事后提问','给描述起标题','礼貌表达不同意见','修改邀请语','讲述一次帮助他人','说明自己喜欢的地方','询问不清楚的要求']
MOVES = ['先听完整经历，再回应特定细节','用户纠正先前一处说法，后文遵从纠正','用户改变计划，保留未改变的条件','用户要求把先前回答说得更简短','用户要求把先前建议改得更礼貌','先问一个必要的澄清问题，再根据答复回应','用户解释自己的感受，回应具体原因','把先前两种建议对照后根据用户偏好选择','用户补充新限制，重新给出合适做法','用户指出助手误解，承认并修正','依据用户先前故事帮写一句结尾','回指助手先前某一项建议并展开','用户先讲目的，后提出含糊的代词问题','区分用户和他人的不同想法','保留用户指定的措辞修改短句','把前文故事换成给同学讲的口吻','用户没有提供关键信息，明确问清而不猜','从前文找出需要先处理的一件事','对前文给出温和追问，不替用户编经历','按前文情境写一条合适的回复','用户撤回一个要求，后文不再沿用','用户要求重排先前活动的先后','用户给出不同听众，调整先前表达','将前文的一段讲述理清原因经过结果','提醒前文仍未确定的信息']
DETAILS = ['需要安静一些','想和一位新朋友一起','材料有限','时间临时变短','担心打扰别人','不太会表达感受','先前说得太笼统','想自己完成主要部分','需要尊重别人的选择','希望说得真诚而简单','不喜欢太热闹','想保留一个自己喜欢的细节','有一项计划临时取消','对方误解了一句话','需要先征求同意','想表达感谢但怕尴尬','需要把任务分清楚','先前承诺还没完成','不确定对方的想法','用户描述了一个小意外']


def job(task, system, payload, metadata, max_tokens=1800, temperature=0):
    prompt = dumps(payload)
    jid = task + '-' + digest({'system':system,'prompt':prompt})[:24]
    return {'id':jid,'task':task,'system':system,'prompt':prompt,'max_new_tokens':max_tokens,
            'temperature':temperature,'metadata':dict(metadata,input_sha256=digest({'system':system,'prompt':prompt}))}


def generation_jobs(count=20000):
    if not 1 <= count <= len(TOPICS)*len(MOVES)*len(DETAILS):
        raise ValueError('count exceeds independent scenario planning cells')
    cells=list(itertools.product(range(len(TOPICS)),range(len(MOVES)),range(len(DETAILS))))
    # Round-robin topics/moves, deterministic but not contiguous repetitions.
    cells.sort(key=lambda x:digest(x))
    for i,(t,m,d) in enumerate(cells[:count]):
        turns = 1 if i % 10 == 0 else 2 + i % 5
        plan={'topic':TOPICS[t],'interaction_goal':MOVES[m],'circumstance':DETAILS[d],
              'turns':turns,'grade_band':1+i%6,'scene_index':i,
              'unique_scene_requirement':'围绕本场景具体事件和沟通目标创作；不可只替换名字、物品或照搬固定句式。'}
        yield job('generate-natural-dialogue',GEN_SYSTEM,plan,{'plan':plan,'synthetic':True,'review_required':True},1800,.8)


def review_job(row):
    return job('review-legacy-row',REVIEW_SYSTEM,{'row_id':row['id'],'category':row.get('category'),
               'messages':row['messages'],'source':row.get('source')},
               {'row_id':row['id'],'row_sha256':digest(row),'messages_sha256':digest(row['messages'])},2200)


def prepare_knowledge_all(out,prior):
    """All frozen science+curated train rows; never supervise source audit-only thoughts."""
    from curate_legacy_course import rows,sha,structure
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    prior_jobs={r['id']:r for _,r in rows(Path(prior)/'review-jobs.jsonl')}
    sources=[('science',Path('data/knowledge-course-v4/train.jsonl')),('curated',Path('data/curated-knowledge-v1/train.jsonl'))]
    seen=set();jobs={};counts={};duplicates=[];candidates=[]
    for source_name,p in sources:
        counts[source_name]={'source_rows':0,'selected_rows':0}
        for line,r in rows(p):
            counts[source_name]['source_rows']+=1;structure(r['messages']);key=digest(r['messages'])
            if key in seen:
                duplicates.append({'source':str(p),'line':line,'row_id':r['id'],'messages_sha256':key});continue
            seen.add(key);candidates.append(r);j=review_job(r)
            if j['id'] in jobs:raise ValueError('teacher job collision')
            jobs[j['id']]=j;counts[source_name]['selected_rows']+=1
    overlap=set(prior_jobs)&set(jobs)
    mismatched=[jid for jid in overlap if digest(prior_jobs[jid])!=digest(jobs[jid])]
    if mismatched:raise ValueError('same task ID changed full job hash; cannot reuse prior teacher result')
    with (out/'review-candidates.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for r in candidates:f.write(dumps(r)+'\n')
    for filename,values in [('review-jobs.jsonl',jobs.values()),('additional-review-jobs.jsonl',[r for jid,r in jobs.items() if jid not in overlap])]:
        with (out/filename).open('x',encoding='utf-8',newline='\n') as f:
            for j in values:f.write(dumps(j)+'\n')
    with (out/'prior-job-reuse.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for jid in sorted(overlap):f.write(dumps({'job_id':jid,'input_sha256':jobs[jid]['metadata']['input_sha256'],'job_sha256':digest(jobs[jid]),'reuse_only_if_raw_hashes_match':True})+'\n')
    manifest={'schema':'knowledge-review-v2','training_ready':False,'deployment':False,'teacher_review_completed':False,
       'sources':[{'name':name,'path':str(p),'sha256':sha(p)} for name,p in sources],
       'counts':counts,'complete_message_duplicates_excluded':duplicates,'pending_review':len(jobs),
       'prior_review_jobs_sha256':sha(Path(prior)/'review-jobs.jsonl'),'prior_job_id_intersection':len(overlap),
       'prior_only_jobs':len(set(prior_jobs)-set(jobs)),'additional_jobs':len(set(jobs)-overlap),'intersection_full_job_hash_mismatches':len(mismatched),
       'source_freeze':'candidate rows preserve all original question/options/answer and audit-only thought fields; messages and teacher prompt never supervise source_thought_audit_only',
       'semantic_policy':'teacher checks actual question/choices and answer; uncertain reject; original source is not proof of correctness; no expert-certification claim',
       'dictionary_policy':'this science/basic-knowledge pool is independent of rare-character and pronunciation supplements',
       'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(dumps(manifest));return manifest


def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--count',type=int,default=20000)
    p.add_argument('--knowledge-all',action='store_true');p.add_argument('--prior',default='data/legacy-reviewed-course-v1/knowledge-review')
    a=p.parse_args()
    if a.knowledge_all:prepare_knowledge_all(a.out,a.prior);return
    a.out.mkdir(parents=True,exist_ok=False)
    with (a.out/'generation.jobs.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for j in generation_jobs(a.count):f.write(dumps(j)+'\n')
    (a.out/'contract.json').write_text(dumps({'schema':'offline-teacher-jobs-v1','planned':a.count,
        'ordinary_single_turn_share':.1,'multi_turns':'2-6','expected_output_fields':['job_id','input_sha256','raw_text','finish_reason','prompt_tokens','completion_tokens','elapsed_seconds'],
        'input_sha256':'sha256(canonical JSON {system,prompt}, UTF-8, ensure_ascii=false, sort_keys=true, separators=comma/colon)',
        'readiness':'jobs are ungenerated/unreviewed; no training authorization conferred','expert_certification':False})+'\n',encoding='utf-8')
    print(dumps({'jobs':a.count,'out':str(a.out)}))


if __name__=='__main__':main()
