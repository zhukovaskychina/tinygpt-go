"""Fail-closed legacy curation; offline oracles and semantic review are distinct gates."""
import argparse
import collections
import hashlib
import json
import math
import importlib.util
from pathlib import Path
import re
import time
from fractions import Fraction

from prepare_legacy_course_review import dumps,digest,review_job,REVIEW_SYSTEM,job
from prompt_contract import normalize_messages,validate_task_tag_free,TASK_LABELS
from validate_rule_expansion import exact,fact_expression


def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def rows(p):
    with Path(p).open(encoding='utf-8-sig') as f:
        for i,l in enumerate(f,1):
            if l.strip():yield i,json.loads(l)


def structure(messages,context=2048):
    if not messages or len(messages)%2:raise ValueError('odd/empty messages')
    for i,m in enumerate(messages):
        if m.get('role')!=('user' if i%2==0 else 'assistant'):raise ValueError('role order')
        if not isinstance(m.get('content'),str) or not m['content'].strip() or any(c in m['content'] for c in '\r\n'):
            raise ValueError('empty/multiline; no silent truncation')
        if any(tag in m['content'] for tag in TASK_LABELS):raise ValueError('task tag anywhere in user/assistant content')
    validate_task_tag_free(messages)
    if 100+sum(len(m['content'])+3 for m in messages)>context:raise ValueError('over context')


def number(s):
    s=s.strip().rstrip('。')
    m=re.fullmatch(r'(?:(-?\d+)又)?(\d+)分之(-?\d+)',s)
    if m:return Fraction(m[1] or 0)+Fraction(int(m[3]),int(m[2]))
    return Fraction(s)


def expr(s):
    s=re.sub(r'(\d+)又(\d+)分之(\d+)',lambda m:f'({m[1]}+{m[3]}/{m[2]})',s)
    s=re.sub(r'(\d+)分之(\d+)',lambda m:f'({m[2]}/{m[1]})',s)
    for a,b in [('除以','/'),('乘','*'),('加','+'),('减','-'),('的和','')]:s=s.replace(a,b)
    return exact(s)


def math_expected(q):
    """Read actual question, never trust stored answer/nums/category metadata."""
    q=q.removesuffix('请写出推导过程。')
    m=re.fullmatch(r'请计算(.+)。',q)
    if m:
        raw=m[1]
        par=re.fullmatch(r'(.+加.+)的和(乘|除以)(.+)',raw)
        if par:raw='('+par[1]+')'+par[2]+par[3]
        if re.fullmatch(r'[\d.又分之加减乘除以()+\-×÷*/]+',raw):return expr(raw)
    m=re.fullmatch(r'请比较(.+)和(.+)的大小。',q)
    if m:
        a,b=number(m[1]),number(m[2]);return '大于' if a>b else '小于' if a<b else '等于'
    patterns=[
      (r'(?:一个)?三角形底(\d+)高(\d+)，?(?:它的)?面积是多少？',lambda a,b:a*b/2),
      (r'(?:一个)?长方形长(\d+)宽(\d+)，(?:它的)?面积是多少？',lambda a,b:a*b),
      (r'(?:一个)?长方形长(\d+)宽(\d+)，(?:它的)?周长是多少？',lambda a,b:2*(a+b)),
      (r'(?:一个)?正方形边长(\d+)，(?:它的)?面积是多少？',lambda a:a*a),
      (r'(?:一个)?正方形边长(\d+)，(?:它的)?周长是多少？',lambda a:4*a),
      (r'平行四边形底(\d+)高(\d+)，面积是多少？',lambda a,b:a*b),
      (r'平行四边形两条边是(\d+)和(\d+)，周长是多少？',lambda a,b:2*(a+b)),
      (r'梯形上底(\d+)下底(\d+)高(\d+)，面积是多少？',lambda a,b,c:(a+b)*c/2),
      (r'三角形两个角是(\d+)度和(\d+)度，第三个角是多少度？',lambda a,b:180-a-b),
      (r'长方体长(\d+)宽(\d+)高(\d+)，体积是多少？',lambda a,b,c:a*b*c),
      (r'正方体边长(\d+)，体积是多少？',lambda a:a**3),
      (r'圆周率是3，圆的中心到边是(\d+)，面积是多少？',lambda a:3*a*a),
      (r'求(\d+)和(\d+)的最大公约数。',lambda a,b:Fraction(math.gcd(int(a),int(b)))),
      (r'求(\d+)和(\d+)的最小公倍数。',lambda a,b:Fraction(math.lcm(int(a),int(b)))),
      (r'小明买(\d+)支铅笔，每支(\d+)元，一共多少元？',lambda a,b:a*b),
      (r'每天做(\d+)道题，(\d+)天一共做多少道题？',lambda a,b:a*b),
      (r'把(\d+)个苹果平均分给(\d+)个人，每人多少个？',lambda a,b:a/b),
      (r'一本书(\d+)页，每天读(\d+)页，几天读完？',lambda a,b:Fraction(math.ceil(a/b))),
      (r'小明有(\d+)元，买了(\d+)个(\d+)元的本子，还剩多少元？',lambda a,b,c:a-b*c),
      (r'(\d+)的百分之(\d+)是多少？',lambda a,b:a*b/100),
      (r'(\d+)是(\d+)的百分之多少？',lambda a,b:a/b*100),
    ]
    for pattern,fn in patterns:
        m=re.fullmatch(pattern,q)
        if m:return fn(*map(Fraction,m.groups()))
    # Real-world walking at 74 km/h and similarly implausible contexts are excluded.
    m=re.fullmatch(r'小明每小时走(\d+)千米，走(\d+)小时，一共走多少千米？',q)
    if m:
        a,b=map(int,m.groups())
        if a>8 or b>12:raise ValueError('implausible walking scenario')
        return Fraction(a*b)
    m=re.fullmatch(r'([\d、]+)的平均数是多少？',q)
    if m:
        ns=list(map(int,m[1].split('、')));return Fraction(sum(ns),len(ns))
    m=re.fullmatch(r'请找出([-\d、]+)中(最大|最小)的数。',q)
    if m:return Fraction((max if m[2]=='最大' else min)(map(int,m[1].split('、'))))
    m=re.fullmatch(r'请把(\d+)分之(\d+)化成最简分数。',q)
    if m:return Fraction(int(m[2]),int(m[1]))
    m=re.fullmatch(r'请把(\d+)比(\d+)化成最简整数比。',q)
    if m:
        a,b=map(int,m.groups());g=math.gcd(a,b);return f'{a//g}比{b//g}'
    m=re.fullmatch(r'把(\d+)按(\d+)比(\d+)分成两份，各是多少？',q)
    if m:
        a,b,c=map(Fraction,m.groups());return (a*b/(b+c),a*c/(b+c))
    m=re.fullmatch(r'解比例：(\d+)比(\d+)等于(\d+)比多少？',q)
    if m:
        a,b,c=map(Fraction,m.groups());return b*c/a
    # Basic one-unknown equations only; square roots/systems/inequalities deliberately isolated.
    m=re.fullmatch(r'请解方程。x加(\d+)等于(\d+)，求x。',q)
    if m:return Fraction(int(m[2])-int(m[1]))
    m=re.fullmatch(r'请解方程。(\d+)x等于(\d+)，求x。',q)
    if m:return Fraction(int(m[2]),int(m[1]))
    m=re.fullmatch(r'请解方程。(\d+)x加(\d+)等于(\d+)，求x。',q)
    if m:return Fraction(int(m[3])-int(m[2]),int(m[1]))
    raise ValueError('unsupported question grammar; quarantined')


def unit_expected(q):
    scales={'千米':('length',1000000),'米':('length',1000),'分米':('length',100),'厘米':('length',10),'毫米':('length',1),
       '吨':('mass',1000000),'千克':('mass',1000),'克':('mass',1),'周':('time',604800),'天':('time',86400),
       '小时':('time',3600),'分钟':('time',60),'秒':('time',1),'元':('money',100),'角':('money',10),'分':('money',1),
       '平方米':('area',10000),'平方分米':('area',100),'平方厘米':('area',1),'立方米':('volume',1000000),
       '立方分米':('volume',1000),'升':('volume',1000),'立方厘米':('volume',1),'毫升':('volume',1)}
    m=re.search(r'目标量：(\d+)([^。]+)。',q)
    if not m:return None
    value,source=int(m[1]),m[2]
    main=re.sub(r'无关记录：[^。]*。','',q)
    main=main.split('。',1)[1]
    patterns=[r'请把目标量换成([^。]+)。',r'目标量等于多少([^？]+)？',r'用([^。]+)表示目标量。',r'将目标量换算成([^。]+)。',r'目标量换成([^后]+)后是多少？',r'求目标量对应的([^数]+)数。',r'如果统一用([^来]+)来计量，目标量是多少？',r'请完成目标量到([^的]+)的单位换算。']
    target=next((x[1] for p in patterns if (x:=re.match(p,main))),None)
    if source not in scales or target not in scales or scales[source][0]!=scales[target][0]:raise ValueError('unit dimension/grammar')
    return Fraction(value*scales[source][1],scales[target][1]),target


def payload(a):
    return a.rsplit('答案：',1)[-1].strip().rstrip('。').removeprefix('x=')


def verify_math(row):
    ms=row['messages']
    if len(ms)!=2:raise ValueError('legacy math followup needs dedicated oracle')
    q,a=ms[0]['content'],ms[1]['content']
    core=re.fullmatch(r'请计算(\d+)([+×÷-])(\d+)，(只给结果|写出简短的计算说明和结果)。',q)
    if core:
        x,op,y,mode=core.groups();x,y=int(x),int(y);v=exact(f'{x}{op}{y}')
        if mode=='只给结果':wanted=f'{v}。'
        else:
            prefix={'+':f'把{x}和{y}合起来','-':f'从{x}中去掉{y}','×':f'{x}个{y}相加','÷':f'因为{y}×{v}={x}，所以{x}÷{y}={v}'}[op]
            wanted=f'{prefix}，结果是{v}。'
        if a!=wanted:raise ValueError('core question/explanation mismatch')
        return {'oracle':'independent-core-text-and-explanation-v1','expression':f'{x}{op}{y}','expected':str(v),'trace':'bounded verified explanation'}
    unit=unit_expected(q)
    expected=unit[0] if unit else math_expected(q)
    out=payload(a)
    if '化成最简分数' in q:
        f=re.fullmatch(r'(\d+)分之(-?\d+)',out)
        if not re.fullmatch(r'-?\d+',out) and (not f or math.gcd(int(f[1]),int(f[2]))!=1):raise ValueError('fraction answer not simplest form')
    if unit:
        if not out.endswith(unit[1]):raise ValueError('unit missing/wrong')
        out=out[:-len(unit[1])]
    if isinstance(expected,tuple):observed=tuple(number(x) for x in out.split('和'))
    elif isinstance(expected,str):observed=out
    else:
        rem=re.fullmatch(r'(\d+)余(\d+)',out)
        if rem:
            m=re.fullmatch(r'请计算(\d+)除以(\d+)。',q)
            if not m or tuple(map(int,rem.groups()))!=divmod(int(m[1]),int(m[2])):raise ValueError('wrong remainder')
            observed=expected
        else:observed=number(out)
    if observed!=expected:raise ValueError('incorrect answer')
    # Retain direct rows only. A correct final number cannot certify a free-form trace.
    if not re.fullmatch(r'答案：[^；。]+。?',a):raise ValueError('free-form trace requires semantic review')
    return {'oracle':'question-text-exact-rational-v1','expected':str(expected),'unit':unit[1] if unit else None,'trace':'direct-only'}


def verify_tools(row):
    ms=row['messages']
    if len(ms)!=4:raise ValueError('unsupported tool loop length')
    q,call,result,answer=[m['content'] for m in ms]
    match=re.fullmatch(r'(?:帮我算一下|帮我算|请计算)(\d+)(加|乘)(\d+)。',q)
    if not match:raise ValueError('unsupported tool request')
    x,op,y=match.groups();x,y=int(x),int(y);value=x+y if op=='加' else x*y
    if not call.startswith('调用：'):raise ValueError('missing tool call')
    obj=json.loads(call.removeprefix('调用：'))
    if set(obj)!= {'name','arguments'} or obj['name'] not in (('add',) if op=='加' else ('mul','multiply')) or obj['arguments']!={'a':x,'b':y}:raise ValueError('tool args differ from actual request')
    if result!=f'结果：{value}' or answer!=f'{x}{op}{y}等于{value}。':raise ValueError('incorrect tool result/final answer')
    return {'oracle':'request-call-result-final-exact-v1','tool':obj['name'],'arguments':obj['arguments'],'result':value}


def verify_size(row):
    q,a=[m['content'] for m in row['messages']]
    clauses=q.split('。');facts=[];query=None
    for clause in clauses:
        clause=clause.strip()
        if not clause:continue
        m=re.fullmatch(r'([^，。？ ]+)(?:比)([^，。？ ]+)(大|小)(吗？)?',clause)
        if m:
            x,y,d,isq=m.groups()
            if isq:query=(x,y,d)
            else:facts.append((x,y) if d=='大' else (y,x))
        elif '比' in clause:raise ValueError('unparsed relation clause')
        elif not (clause in ('请根据已知信息回答','请按这条信息回答','只根据已知条件回答问题','先看这些话','小兔，想一想','我们来看一道题','最后想一下，再回答') or re.fullmatch(r'.+在.+',clause)):
            raise ValueError('unrecognized instruction')
    if not query or not facts:raise ValueError('unsupported reasoning')
    graph=collections.defaultdict(set)
    for x,y in facts:graph[x].add(y)
    def path(x,y):
        seen=set();stack=list(graph[x])
        while stack:
            k=stack.pop()
            if k==y:return True
            if k not in seen:seen.add(k);stack.extend(graph[k])
        return False
    if any(path(x,x) for x in list(graph)):raise ValueError('cycle')
    x,y,d=query
    if d=='小':x,y=y,x
    expected='是' if path(x,y) else '否' if path(y,x) else '无法确定'
    if a!=f'答案：{expected}。':raise ValueError('wrong answer or unverified trace')
    return {'oracle':'actual-text-transitive-closure-v1','edges':facts,'query':query,'expected':expected}


def classify(r):
    cap=r.get('capability');ms=r['messages'];text=''.join(m['content'] for m in ms)
    if any('调用：' in m['content'] for m in ms):return 'tools'
    if cap=='chat' and (r.get('kind') in ('ellipsis','followup','correction') or re.search(r'\d+.*(?:加|减|乘|除|苹果|等于)',ms[0]['content'])):return 'math_followup'
    if cap=='chat' and r.get('category') in ('unfamiliar','out_of_scope'):return 'refusal_specialist'
    if cap=='chat' and r.get('category')=='identity':return 'persona_identity'
    if cap=='chat' and r.get('category')=='essay':return 'essay'
    return {'chat':'ordinary_dialogue','math':'math','cot':'math_cot'}.get(cap,cap or 'unknown')


def reading_span(r):
    q,a=[m['content'] for m in r['messages']]
    if '短文：' not in q or '问题：' not in q:return False
    passage=q.split('短文：',1)[1].rsplit('问题：',1)[0]
    return bool(a) and a in passage


def prepare(source,out,config,per_family=512,reading_limit=3000):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    cfg=json.loads(Path(config).read_text(encoding='utf-8-sig'))
    forbidden=re.compile('|'.join(map(re.escape,cfg['forbidden_entities'])))
    eval_context=set();eval_documents=set()
    for item in cfg['eval_sources']:
        for _,r in rows(item['path']):
            eval_context.add(digest(normalize_messages(r['messages'])[:-1]))
            if r.get('document_id'):eval_documents.add(r['document_id'])
    counts=collections.Counter();families=collections.Counter();excluded=collections.Counter();selected=collections.Counter();content=collections.Counter();seen=set()
    paths={k:out/(k+'.jsonl') for k in ['oracle-ready','review-candidates','review-jobs','ledger']}
    handles={k:p.open('x',encoding='utf-8',newline='\n') for k,p in paths.items()}
    try:
      for line,raw in rows(source):
        r=dict(raw,messages=normalize_messages(raw['messages']));rid=r['id'];kind=classify(r);family=str(r.get('category') or kind);counts[kind]+=1
        record={'id':rid,'source_line':line,'source_sha256':None,'original_sha256':digest(raw),'semantic_kind':kind,'family':family}
        try:
            structure(r['messages'])
            if forbidden.search(''.join(m['content'] for m in r['messages'])):raise ValueError('heldout entity')
            if digest(r['messages'][:-1]) in eval_context or (r.get('document_id') and r['document_id'] in eval_documents):raise ValueError('evaluation context/document overlap')
            if digest(r['messages']) in seen:raise ValueError('duplicate complete dialogue')
            seen.add(digest(r['messages']))
            if re.search(r'傻逼|操你|妈的|杀死|强奸|自杀|毒品|性行为',''.join(m['content'] for m in r['messages'])):raise ValueError('inappropriate content/prefix')
            if kind in ('essay',):raise ValueError('essay delegated to separate per-work review')
            if kind in ('math_followup','refusal_specialist','persona_identity','math_cot'):raise ValueError('specialist or followup not ordinary chat; dedicated semantic/oracle gate unavailable')
            if kind=='math':evidence=verify_math(r)
            elif kind=='tools':evidence=verify_tools(r)
            elif kind=='reasoning':evidence=verify_size(r)
            elif kind in ('reading','ordinary_dialogue','knowledge'):
                if kind=='reading' and not reading_span(r):raise ValueError('reading answer not continuous original quote')
                if kind=='reading' and selected[kind]>=reading_limit:raise ValueError('explicit reading review budget')
                review=review_job(r);handles['review-jobs'].write(dumps(review)+'\n');handles['review-candidates'].write(dumps(r)+'\n')
                selected[kind]+=1;record.update(status='PENDING_TEACHER',job_id=review['id']);handles['ledger'].write(dumps(record)+'\n');continue
            else:raise ValueError('unsupported source capability')
            if families[family]>=per_family and not r.get('core_fact'):raise ValueError('explicit family sampling cap')
            families[family]+=1;selected[kind]+=1;content[kind]+=sum(len(m['content']) for m in r['messages'])
            record.update(status='ORACLE_VERIFIED',evidence=evidence)
            r.update(semantic_kind=kind,review_status='ORACLE_VERIFIED',review_evidence=evidence,source_original_sha256=digest(raw))
            handles['oracle-ready'].write(dumps(r)+'\n')
        except (ValueError,KeyError,ZeroDivisionError,SyntaxError,TypeError) as e:
            reason=str(e);excluded[kind+':'+reason]+=1;record.update(status='EXCLUDED',reason=reason)
        handles['ledger'].write(dumps(record)+'\n')
    finally:
        for h in handles.values():h.close()
    manifest={'schema':'legacy-reviewed-course-v1','source':str(Path(source).resolve()),'source_sha256':sha(source),
       'training_ready':False,'deployment':False,'source_counts':dict(counts),'selected_or_pending':dict(selected),'oracle_families':dict(families),
       'oracle_content_characters':dict(content),'excluded':dict(excluded),'review_pending':sum(selected[x] for x in ('reading','ordinary_dialogue','knowledge')),
       'persona_policy':'user facts are user facts; assistant identity only when asked; no task tags',
       'semantic_limits':['only recognized direct-answer math question families','free-form mathematical trace not certified by final number','old knowledge source facts require semantic review, not expert certification','pending rows NEVER training-ready'],
       'isolation':{'heldout_names':len(cfg['forbidden_entities']),'eval_contexts':len(eval_context),'eval_documents':len(eval_documents),'numeric_fact_isolation':'not certified across old legacy grammar; final integration must isolate or explicitly classify memory'},
       'outputs':{k:{'path':str(p),'sha256':sha(p)} for k,p in paths.items()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(dumps(manifest))


def parse_teacher(output,expected_job):
    if output.get('job_id')!=expected_job['id'] or output.get('input_sha256')!=expected_job['metadata']['input_sha256']:raise ValueError('teacher job/hash mismatch')
    if output.get('job_sha256')!=digest(expected_job):raise ValueError('teacher full job hash mismatch')
    if output.get('finish_reason') not in ('stop','eos','eos_token'):raise ValueError('teacher truncated/nonstop output')
    for key in ('prompt_tokens','completion_tokens'):
        if type(output.get(key))!=int or output[key]<0:raise ValueError('missing/invalid teacher token accounting')
    if type(output.get('elapsed_seconds')) not in (int,float) or not math.isfinite(output['elapsed_seconds']) or output['elapsed_seconds']<0:raise ValueError('missing/invalid teacher elapsed time')
    text=output['raw_text'].strip()
    if text.startswith('```'):text=re.sub(r'^```(?:json)?\s*|\s*```$','',text)
    def unique_pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('duplicate JSON key in teacher output')
            result[key]=value
        return result
    result=json.loads(text,object_pairs_hook=unique_pairs,parse_constant=lambda value:(_ for _ in ()).throw(ValueError('nonfinite teacher JSON')))
    if not isinstance(result,dict):raise ValueError('teacher output not object')
    return result


def apply_review(r,review,expected_job):
    result=parse_teacher(review,expected_job)
    decision=result.get('decision')
    confidence=result.get('confidence')
    if decision not in ('accept','revise') or type(confidence) not in (int,float) or not math.isfinite(confidence) or not .9<=confidence<=1:raise ValueError('teacher rejected/low confidence')
    v3=expected_job.get('metadata',{}).get('review_schema') in ('semantic-review-v3','semantic-review-v4')
    v4=expected_job.get('metadata',{}).get('review_schema')=='semantic-review-v4'
    expected_kind=expected_job['metadata']['declared_semantic_kind'] if v3 else classify(r)
    actual_kind=result.get('semantic_category') if v3 else result.get('category')
    if actual_kind!=expected_kind:raise ValueError('teacher changed semantic category; needs separate gate')
    if v3 and expected_kind=='other':raise ValueError('other/specialist source isolated from formal course')
    checks=result.get('checks',{})
    required=('age','correctness','persona','naturalness')+(('source_integrity','execution_truth') if v4 else ())
    for key in required:
        if checks.get(key) is not True:raise ValueError('failed semantic '+key)
    messages=result.get('messages');structure(messages)
    if len(messages)!=len(r['messages']):raise ValueError('review changed dialogue turn count')
    if any(a['content']!=b['content'] for a,b in zip(messages,r['messages']) if b['role']=='user'):raise ValueError('review modified original user/passage')
    if decision=='accept' and messages!=r['messages']:raise ValueError('accept altered messages')
    differences=[{'assistant_turn':i//2+1,'before':before['content'],'after':after['content'],'reason':result.get('reason')}
                 for i,(before,after) in enumerate(zip(r['messages'],messages)) if before['content']!=after['content']]
    if decision=='revise' and not differences:raise ValueError('revise has no actual correction')
    if not result.get('reason') or not result.get('evidence'):raise ValueError('missing semantic evidence/reason')
    source_text=''.join(m['content'] for m in r['messages'])
    for evidence in result['evidence']:
        if not isinstance(evidence,dict) or not evidence.get('quote') or evidence['quote'] not in source_text or not evidence.get('explanation'):
            raise ValueError('unsupported semantic evidence quote')
    if len(messages)>2 and expected_kind=='ordinary_dialogue' and checks.get('history_dependency') is not True:raise ValueError('fake multiturn')
    if v4:
        flags=review_red_flags(dict(r,messages=messages))
        if flags:raise ValueError('independent semantic red flag:'+','.join(flags))
    out=dict(r,messages=messages,review_status='TEACHER_REVIEWED_PENDING_INDEPENDENT_AUDIT',teacher_review=result,
             source_original_sha256=digest(r),review_job_id=expected_job['id'],review_diff=differences)
    if v3:
        out.update(semantic_kind=expected_kind,original_capability=r.get('capability'),capability={'ordinary_dialogue':'chat'}.get(expected_kind,expected_kind),
          subject={'ordinary_dialogue':'language_dialogue','math':'mathematics'}.get(expected_kind,expected_kind))
        if expected_kind=='math':out['additional_required_gate']='program oracle or stable mathematical-definition audit; teacher acceptance alone is not an oracle'
    if expected_kind=='reading' and not reading_span(out):raise ValueError('reading revision not original quote')
    return out


def review_red_flags(r):
    """Narrow high-precision quarantine from actual pilot failures, not semantic certification."""
    users=''.join(m['content'] for m in r['messages'] if m['role']=='user');answers=''.join(m['content'] for m in r['messages'] if m['role']=='assistant');flags=[]
    if '[链接]' in answers or re.search(r'(?:我为|已为|已经为).{0,35}(?:生成|创建).{0,20}(?:私人链接|邀请链接)|已经(?:发送|预约|购买|办理)',answers):flags.append('unexecuted_action_or_placeholder_link')
    if len({x for x in ('肾萎缩','尿毒症','肾小球','肾衰竭','肾盂肾炎','肾皮质坏死','透析','肌酐') if x in users})>=3:flags.append('dense_clinical_reading_not_elementary')
    if re.search(r'学名[：:]\s*[，。；]|即是、\s*、|瑞典语[：:]\s*[）)]',users):flags.append('source_text_missing_fields')
    if '短文：' in users and re.search(r'（\s*）|\(\s*\)',users) and 'source_text_missing_fields' not in flags:flags.append('source_text_missing_fields')
    if '广义相对论' in users and ('数学方法' in users or '数学方法' in answers):flags.append('incorrect_specialist_premise')
    if r.get('category')=='multi_turn' and re.search(r'还不会自己算|还是不会算|只听懂了一点',answers):flags.append('out_of_scope_specialist_refusal_course')
    return flags


def generated_candidate(output,expected_job,forbidden=()):
    r=parse_teacher(output,expected_job);paired=expected_job['metadata'].get('output_format')=='turn-pairs-v2'
    if paired:
        pairs=r.get('turns')
        if not isinstance(pairs,list) or 'messages' in r:raise ValueError('paired schema requires turns only, not messages/role repair')
        ms=[]
        for pair in pairs:
            if not isinstance(pair,dict) or set(pair)!={'user','assistant'}:raise ValueError('turn pair must contain exactly user and assistant strings')
            if any(not isinstance(pair[k],str) or not pair[k].strip() for k in ('user','assistant')):raise ValueError('turn pair has empty/nonstring speaker')
            ms.extend([{'role':'user','content':pair['user']},{'role':'assistant','content':pair['assistant']}])
    else:ms=r.get('messages')
    structure(ms)
    plan=expected_job['metadata']['plan']
    if len(ms)!=2*plan['turns']:raise ValueError('planned turn count differs')
    text=''.join(m['content'] for m in ms)
    if len(text)>1500 or any(len(m['content'])>(120 if paired else 160) for m in ms):raise ValueError('generated length limit')
    if paired and re.search(r'第\d+轮(?:孩子的完整发言|学习伙伴的完整回应)|从第1轮user正文逐字复制',text):raise ValueError('unfilled output skeleton placeholder')
    if any(x in text for x in forbidden):raise ValueError('heldout name in generated dialogue')
    if re.search(r'调用：|结果：|推导：|答案：|傻逼|杀死|强奸|毒品|性行为',text):raise ValueError('specialist/inappropriate generated content')
    if not r.get('scenario_summary'):raise ValueError('missing independent scenario summary')
    deps=r.get('dependency_checks')
    if not isinstance(deps,list) or (len(ms)>2 and not deps):raise ValueError('no history dependency constraint')
    for d in deps:
        at,ht=d.get('assistant_turn'),d.get('history_turn')
        if type(at)!=int or type(ht)!=int or not 1<=ht<at<=len(ms)//2:raise ValueError('dependency does not cite earlier user turn')
        quote=d.get('evidence_quote','')
        if not quote or quote not in ms[(ht-1)*2]['content'] or not d.get('required_semantics'):raise ValueError('dependency quote/meaning absent')
    if review_red_flags({'messages':ms}):raise ValueError('generated semantic red flag')
    candidate={'id':'natural-'+digest(ms),'messages':ms,'capability':'chat','subject':'language_dialogue',
            'category':'natural-generated','source':'private-qwen25-synthetic','split':'train','synthetic':True,
            'generation_job_id':expected_job['id'],'generation_input_sha256':expected_job['metadata']['input_sha256'],
            'generation_job_sha256':digest(expected_job),'scenario_plan':plan,'scenario_summary':r['scenario_summary'],
            'dependency_checks':deps,'review_status':'PENDING_TEACHER_REVIEW'}
    if paired:candidate.update(generation_raw_turn_pairs=r['turns'],offline_transformations=['explicit_lossless_user_assistant_pair_flattening'])
    return candidate


def ingest(jobs_path,raw_path,out,mode,candidates=None,config=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    jobs={j['id']:j for _,j in rows(jobs_path)}
    source={r['id']:r for _,r in rows(candidates)} if candidates else {}
    cfg=json.loads(Path(config).read_text(encoding='utf-8-sig')) if config else {}
    seen_jobs=set();seen_messages=set();counts=collections.Counter()
    name='generated-candidates' if mode=='generate' else 'teacher-reviewed'
    with (out/(name+'.jsonl')).open('x',encoding='utf-8',newline='\n') as accepted,(out/'ingest-ledger.jsonl').open('x',encoding='utf-8',newline='\n') as ledger,(out/'next-review.jobs.jsonl').open('x',encoding='utf-8',newline='\n') as nxt:
      for line,raw in rows(raw_path):
        jid=raw.get('job_id');record={'raw_line':line,'job_id':jid,'raw_sha256':digest(raw)}
        try:
            if jid not in jobs:raise ValueError('unknown teacher job')
            if jid in seen_jobs:raise ValueError('duplicate teacher job')
            seen_jobs.add(jid);j=jobs[jid]
            if mode=='generate':r=generated_candidate(raw,j,cfg.get('forbidden_entities',[]))
            else:
                rid=j['metadata']['row_id']
                if rid not in source:raise ValueError('missing source candidate')
                original=source[rid]
                if digest(original)!=j['metadata']['row_sha256']:raise ValueError('source row changed after job preparation')
                record['source_independent_flags']=review_red_flags(original)
                r=apply_review(original,raw,j)
                # Never permit a reviewer to introduce held-out user facts or unsafe prefixes.
                if any(name in ''.join(m['content'] for m in r['messages']) for name in cfg.get('forbidden_entities',[])):raise ValueError('review introduced heldout entity')
            key=digest(r['messages'])
            if key in seen_messages:raise ValueError('duplicate complete output dialogue')
            seen_messages.add(key);accepted.write(dumps(r)+'\n')
            if mode=='generate':
                if j['metadata'].get('output_format')=='turn-pairs-v2':
                    from prepare_dialogue_review_v3 import semantic_review_job
                    nxt.write(dumps(semantic_review_job(r,'ordinary_dialogue',version='v4'))+'\n')
                else:nxt.write(dumps(review_job(r))+'\n')
            record.update(status=r['review_status'],row_id=r['id'],messages_sha256=key);counts['accepted_pending_next_gate']+=1
        except (ValueError,KeyError,TypeError,IndexError) as e:
            record.update(status='REJECTED',reason=str(e));counts['rejected:'+str(e)]+=1
        ledger.write(dumps(record)+'\n')
    manifest={'schema':'legacy-teacher-ingest-v1','mode':mode,'training_ready':False,'counts':dict(counts),
      'pending_missing_jobs':len(set(jobs)-seen_jobs),'jobs_sha256':sha(jobs_path),'raw_sha256':sha(raw_path),
      'candidates_sha256':sha(candidates) if candidates else None,'next_gate':'semantic teacher review' if mode=='generate' else 'independent stratified full-dialogue audit and final course isolation',
      'outputs':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(dumps(manifest))


def reuse_character(out):
    """Reuse existing independent field audit, rerun it against current frozen bytes."""
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    checker=Path('out/course-expansion-20261203/verify_character_source_fields.py')
    spec=importlib.util.spec_from_file_location('independent_character_fields',checker)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    report=module.verify()
    source=Path('data/character-knowledge-v1/train.jsonl')
    with (out/'source-field-verified.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for _,r in rows(source):
            structure(r['messages'])
            r=dict(r,review_status='SOURCE_FIELD_VERIFIED',source_original_sha256=digest(r),
               review_evidence={'method':'existing independent full source-field recheck rerun','checker_sha256':sha(checker),
                  'limits':'one pinned dictionary factual field, not complete modern linguistic/expert certification'})
            f.write(dumps(r)+'\n')
    report.update(source_train_sha256=sha(source),checker_sha256=sha(checker),
                  training_ready=False,semantic_limits='source field fidelity only; one listed reading, not all readings or grade certification')
    (out/'field-recheck.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(dumps(report))


def verify_selected(base,expanded,out):
    base=Path(base);paths=[base/'base-review-v2/oracle-ready.jsonl',base/'base-review-v2/review-candidates.jsonl',base/'knowledge-review/review-candidates.jsonl',base/'character-field-review/source-field-verified.jsonl']
    needed={};counts=collections.Counter();content=collections.Counter();verified=collections.Counter();started=time.monotonic()
    for p in paths:
        for _,r in rows(p):
            structure(r['messages']);needed[digest(r['messages'])]=str(p);counts[str(p)]+=1
            content[str(p)]+=sum(len(m['content']) for m in r['messages'])
            if r.get('review_status')=='ORACLE_VERIFIED':
                kind=r['semantic_kind'];{'math':verify_math,'reasoning':verify_size,'tools':verify_tools}[kind](r);verified[kind]+=1
    found=set()
    for _,r in rows(expanded):
        key=digest(r['messages'])
        if key in needed:found.add(key)
    if set(needed)!=found:raise ValueError('selected old row absent from frozen expanded source')
    report={'expanded_source_sha256':sha(expanded),'selected_source_rows':dict(counts),'content_characters':dict(content),
      'unique_selected_messages':len(needed),'found_in_frozen_expanded':len(found),'missing':0,'fresh_oracle_recheck':dict(verified),
      'selected_files':{str(p):sha(p) for p in paths},'elapsed_seconds':time.monotonic()-started,
      'training_ready':False,'teacher_pending':True,'processing_inputs':{str(p):sha(p) for p in [Path(__file__),Path(__file__).with_name('prepare_legacy_course_review.py'),Path('out/course-expansion-20261203/composition-inputs.json'),Path('out/units-contract-20m-20261203/reference/persona.json')]}}
    with Path(out).open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(dumps(report))


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('prepare');a.add_argument('--source',default='data/elementary-comprehensive-v3/train.jsonl');a.add_argument('--out',required=True);a.add_argument('--config',default='out/course-expansion-20261203/composition-inputs.json');a.add_argument('--per-family',type=int,default=512);a.add_argument('--reading-limit',type=int,default=3000)
    a=sub.add_parser('ingest');a.add_argument('--jobs',required=True);a.add_argument('--raw',required=True);a.add_argument('--out',required=True);a.add_argument('--mode',choices=('generate','review'),required=True);a.add_argument('--candidates');a.add_argument('--config',default='out/course-expansion-20261203/composition-inputs.json')
    a=sub.add_parser('reuse-character');a.add_argument('--out',required=True)
    a=sub.add_parser('verify-selected');a.add_argument('--base',default='data/legacy-reviewed-course-v1');a.add_argument('--expanded',default='data/elementary-expanded-v1/train.candidate.jsonl');a.add_argument('--out',required=True)
    a=p.parse_args()
    if a.command=='prepare':prepare(a.source,a.out,a.config,a.per_family,a.reading_limit)
    elif a.command=='ingest':ingest(a.jobs,a.raw,a.out,a.mode,a.candidates,a.config)
    elif a.command=='reuse-character':reuse_character(a.out)
    elif a.command=='verify-selected':verify_selected(a.base,a.expanded,a.out)


if __name__=='__main__':main()
