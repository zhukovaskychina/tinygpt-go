#!/usr/bin/env python3
"""Read-only source inventory; content diagnostics are not curriculum certification."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re

TAGS = ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
POEM = '床前明月光疑是地上霜举头望明月低头思故乡'
OPERATIONS = {'加上':'+','加':'+','+':'+','减去':'-','减':'-','-':'-',
              '乘以':'*','乘':'*','×':'*','*':'*','除以':'/','除':'/','÷':'/','/':'/'}
EXPRESSION = re.compile(r'^(?:请计算|请你计算|帮我算算|请问|算一下|计算)?(\d+)(加上|减去|乘以|除以|加|减|乘|除|[+\-×÷*/])(\d+)(?:等于几|等于多少|的结果|的和|是多少|[。？?=])*$')


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()


def untag(text):
    for tag in TAGS:
        if text.startswith(tag):return text[len(tag):]
    return text


def arithmetic(question, answer):
    match=EXPRESSION.fullmatch(untag(question).replace(' ',''))
    if not match:return None
    a,op,b=match.groups();a,b=int(a),int(b);op=OPERATIONS[op]
    if op=='/' and not b:return None
    expected=a+b if op=='+' else a-b if op=='-' else a*b if op=='*' else a/b
    payload=answer.rsplit('答案：',1)[-1].strip()
    remainder=re.fullmatch(r'(\d+)余(\d+)[。.!！]?',payload)
    if remainder and op=='/':
        observed=(int(remainder[1]),int(remainder[2]));expected=divmod(a,b)
        return {'a':a,'b':b,'op':op,'expected':list(expected),'observed':list(observed),'correct':observed==expected,'answer_format':'quotient_remainder'}
    final=re.findall(r'答案：(-?\d+(?:\.\d+)?)(?:[。.!！]|$)',answer)
    if final:observed=float(final[-1])
    else:
        bare=re.fullmatch(r'(?:等于)?(-?\d+(?:\.\d+)?)[。.!！]?',answer.strip())
        if not bare:return None
        observed=float(bare.group(1))
    return {'a':a,'b':b,'op':op,'expected':expected,'observed':observed,'correct':observed==expected}


def math_gold(question, answer):
    """Independent exact rational checker for explicitly recognized whole tasks."""
    q=untag(question).strip();simple=arithmetic(q,answer)
    if simple:return {**simple,'topic':'integer_'+simple['op']}
    payload=answer.rsplit('答案：',1)[-1].strip().rstrip('。')
    topic=None;expected=None
    m=re.fullmatch(r'请计算(\d+\.\d+)(加|减|乘|除以)(\d+(?:\.\d+)?)。',q)
    if m:
        a,op,b=m.groups();a,b=Fraction(a),Fraction(b);topic='decimal_'+op
        expected=a+b if op=='加' else a-b if op=='减' else a*b if op=='乘' else a/b
    m=re.fullmatch(r'请计算(\d+)分之(\d+)(加|减|乘|除以)(\d+)分之(\d+)。',q)
    if m:
        d,a,op,e,b=m.groups();a,b=Fraction(int(a),int(d)),Fraction(int(b),int(e));topic='fraction_'+op
        expected=a+b if op=='加' else a-b if op=='减' else a*b if op=='乘' else a/b
    m=re.fullmatch(r'(?:请解方程。)?x加(\d+)等于(\d+)，(?:求x|x是多少)[。？?]',q)
    if m:expected=Fraction(int(m[2])-int(m[1]));topic='equation_x_plus';payload=payload.removeprefix('x=')
    m=re.fullmatch(r'(长方形长|平行四边形底)(\d+)(?:宽|高)(\d+)，面积是多少？',q)
    if m:expected=Fraction(int(m[2])*int(m[3]));topic='rectangle_area' if m[1]=='长方形长' else 'parallelogram_area'
    m=re.fullmatch(r'小明有一本(\d+)元的书，买了(\d+)本，一共多少元？',q)
    if m:expected=Fraction(int(m[1])*int(m[2]));topic='shopping_multiply'
    m=re.fullmatch(r'一本书(\d+)页，已经读了(\d+)页，还剩多少页？',q)
    if m:expected=Fraction(int(m[1])-int(m[2]));topic='reading_pages_subtract'
    m=re.fullmatch(r'把(\d+)和(\d+)加起来是多少？',q)
    if m:expected=Fraction(int(m[1])+int(m[2]));topic='integer_+'
    m=re.fullmatch(r'请比较(\d+)和(\d+)的大小。',q)
    if m:
        expected='大于' if int(m[1])>int(m[2]) else '小于' if int(m[1])<int(m[2]) else '等于'
        return {'topic':'integer_compare','correct':payload==expected,'expected':expected,'observed':payload}
    if topic is None:return None
    fraction=re.fullmatch(r'(\d+)分之(-?\d+)',payload)
    try:observed=Fraction(int(fraction[2]),int(fraction[1])) if fraction else Fraction(payload)
    except (ValueError,ZeroDivisionError):return {'topic':topic,'correct':False,'expected':str(expected),'observed':payload,'gold_format_invalid':True}
    return {'topic':topic,'correct':observed==expected,'expected':str(expected),'observed':str(observed)}


def reading_support(question,answer):
    if '短文：' not in question or '问题：' not in question:return None
    passage=question.split('短文：',1)[1].rsplit('问题：',1)[0]
    return answer.strip() in passage


def essay_flags(text):
    return {'repeated_substring':bool(re.search(r'(.{2,16})\1{4,}',text,re.S)),
            'trailing_digits':bool(re.search(r'\d[\d\s]{2,}$',text)),
            'header_marker':bool(re.search(r'^(?:【作文】|题目|标题|作文题|第.{0,5}篇)',text)),
            'word_count_marker':bool(re.search(r'字数[：:（(]|\d+字[。.!！]?$|[（(]\d+[）)]',text))}


def iter_source(path, raw_essay=False):
    with Path(path).open(encoding='utf-8-sig') as f:
        for line_no,line in enumerate(f,1):
            if not line.strip():continue
            row=json.loads(line)
            if not raw_essay and 'messages' not in row and isinstance(row.get('question'),str) and isinstance(row.get('answer'),str):
                row={**row,'capability':'knowledge','messages':[{'role':'user','content':row['question']},{'role':'assistant','content':row['answer']}]}
            if raw_essay:
                raw=row;row={'capability':'essay','category':'essay-raw','source':'BNU-original',
                    'title':raw.get('title',''),'grade':raw.get('grade',raw.get('grade_name')),
                    'raw_keys':sorted(raw),'messages':[{'role':'user','content':'请以《'+raw.get('title','')+'》为题写一篇作文。'},
                                                        {'role':'assistant','content':raw.get('content','')}]}
            yield line_no,row


def audit_jsonl(path,raw_essay=False):
    caps=Counter();categories=Counter();sources=Counter();grade=Counter();rawkeys=Counter();category_by_cap=defaultdict(Counter)
    dialogs=set();questions={};conflicts=set();content_tokens=0;tagged=0;users=0;rows=0
    cap_unique=defaultdict(set);q_unique=defaultdict(set);cap_tokens=Counter();max_input=Counter();max_output=Counter()
    ar=Counter();ar_examples=[];coverage={op:set() for op in '+-*/'}
    reading=Counter();reading_examples=[];essay=Counter();essay_examples=[];topic=Counter();poem=Counter()
    for line_no,row in iter_source(path,raw_essay):
        rows+=1;messages=row.get('messages',[])
        if not messages:continue
        cap=row.get('capability') or ('reading' if row.get('category')=='reading' else 'knowledge' if row.get('category','').startswith('commonsense') else 'poetry' if row.get('task')=='poetry' else 'unknown')
        category=row.get('category',row.get('task',cap));caps[cap]+=1;categories[category]+=1;category_by_cap[cap][category]+=1;sources[row.get('source','unspecified')]+=1
        normalized=[{'role':m.get('role'),'content':untag(m.get('content','')) if m.get('role')=='user' else m.get('content','')} for m in messages]
        dh=digest(json.dumps(normalized,ensure_ascii=False,sort_keys=True,separators=(',',':')))
        dialogs.add(dh);cap_unique[cap].add(dh)
        q=normalized[0]['content'];qh=digest(q);q_unique[cap].add(qh)
        answers=[m['content'] for m in normalized if m['role']=='assistant'];answer='\n'.join(answers);ah=digest(answer)
        if qh in questions and questions[qh]!=ah:conflicts.add(qh)
        else:questions.setdefault(qh,ah)
        text=''.join(m['content'] for m in normalized);content_tokens+=len(text);cap_tokens[cap]+=len(text)
        for m in messages:
            if m.get('role')=='user':
                users+=1;tagged+=int(any(m.get('content','').startswith(t) for t in TAGS));max_input[cap]=max(max_input[cap],len(m.get('content','')))
            else:max_output[cap]=max(max_output[cap],len(m.get('content','')))
        if '静夜思' in text:poem['title_rows']+=1
        han=''.join(re.findall(r'[\u4e00-\u9fff]',answer))
        if POEM in han:poem['full_common_text_rows']+=1
        if cap=='math':
            result=arithmetic(q,answers[-1] if answers else '')
            if result:
                ar['parseable']+=1;ar['correct' if result['correct'] else 'incorrect']+=1
                if not result['correct'] and len(ar_examples)<12:ar_examples.append({'line':line_no,'question':q,'answer':answer,'check':result})
                if result['a']<=9 and result['b']<=9 and result['correct']:coverage[result['op']].add((result['a'],result['b']))
            else:ar['not_checked']+=1
        if cap=='reading':
            supported=reading_support(q,answers[-1] if answers else '')
            reading['answer_in_passage' if supported else 'answer_not_in_passage' if supported is False else 'unparsed']+=1
            if supported is not True and len(reading_examples)<8:reading_examples.append({'line':line_no,'question':q[:400],'answer':answer})
        if cap=='essay':
            flags=essay_flags(answer);essay.update(k for k,v in flags.items() if v)
            if any(flags.values()) and len(essay_examples)<10:essay_examples.append({'line':line_no,'title':row.get('title'), 'flags':flags,'tail':answer[-180:]})
            grade[str(row.get('grade') or 'unknown')]+=1
            rawkeys.update(row.get('raw_keys',[]))
            title=row.get('title') or q
            for name,words in {'family':('妈妈','爸爸','家人','奶奶','爷爷'),'school':('学校','老师','同学','校园'),'nature':('春','夏','秋','冬','雨','花','树','动物'),'narrative':('一次','那天','难忘'),'imagination':('假如','未来','梦想','想象')}.items():
                if any(w in title for w in words):topic[name]+=1
    required={'+':{(a,b) for a in range(10) for b in range(10)},'-':{(a,b) for a in range(10) for b in range(a+1)},'*':{(a,b) for a in range(1,10) for b in range(1,10)}}
    return {'path':str(Path(path).resolve()),'sha256':sha(path),'rows':rows,'capability_rows':dict(caps),'category_rows':dict(categories),'category_rows_by_capability':{c:dict(v) for c,v in category_by_cap.items()},'source_rows':dict(sources),
        'unique_dialogues':len(dialogs),'duplicate_dialogue_rows':rows-len(dialogs),'unique_first_questions':len(questions),'questions_with_multiple_responses':len(conflicts),
        'conflict_interpretation':'same normalized first question with different full assistant-response sequence; creative/multiturn alternatives are not automatically wrong labels',
        'unique_dialogues_by_capability':{c:len(s) for c,s in cap_unique.items()},'unique_questions_by_capability':{c:len(s) for c,s in q_unique.items()},
        'content_tokens_rows':content_tokens,'content_tokens_by_capability':dict(cap_tokens),'content_token_note':'character counts after leading task-tag removal, includes duplicate rows; NOT unique-token or completeness evidence',
        'tagged_user_messages':tagged,'user_messages':users,'task_tag_rate':tagged/users if users else 0,'max_user_chars':dict(max_input),'max_assistant_chars':dict(max_output),
        'arithmetic':{**dict(ar),'incorrect_examples':ar_examples,'scope':'strict parseable two-integer arithmetic only; all other labels unverified',
        'basic_coverage':{op:{'correct_unique_operand_pairs':len(coverage[op]&pool),'required_pairs':len(pool),'missing_operand_pairs':[list(p) for p in sorted(pool-coverage[op])]} for op,pool in required.items()}},
        'reading':{**dict(reading),'unsupported_examples':reading_examples,'scope':'substring support only, not semantic entailment, difficulty or full QA correctness'},
        'essay':{'signals':dict(essay),'grade_rows':dict(grade),'source_fields':dict(rawkeys),'title_keyword_topic_counts':dict(topic),'examples':essay_examples,'scope':'surface risk flags and title keywords, NOT automatic rejection or reviewed composition quality'},
        'jingyesi':dict(poem),'readiness':'not_ready','quality_limits':['No full human review of correctness, child appropriateness, source license suitability, or curriculum-grade alignment','Category/source labels are inventories, not proof of learning objectives','First-question multi-response counts require task-aware interpretation; missing exact question types not exhaustive semantics']}


def audit_cmrc(path):
    payload=json.loads(Path(path).read_text(encoding='utf-8'));count=0;supported=0;offset_ok=0;max_context=0;questions=set();passages=set();chars=set();examples=[]
    for section in payload.get('data',[]):
        for paragraph in section.get('paragraphs',[]):
            context=paragraph['context'];max_context=max(max_context,len(context));passages.add(digest(context));chars.update(context)
            for qa in paragraph.get('qas',[]):
                if not qa.get('answers'):continue
                count+=1;questions.add(digest(context+'\n'+qa['question']));chars.update(qa['question'])
                ans=qa['answers'][0];a=ans['text'];chars.update(a);supported+=a in context
                start=ans.get('answer_start');correct=isinstance(start,int) and context[start:start+len(a)]==a;offset_ok+=correct
                if not correct and len(examples)<8:examples.append({'id':qa['id'],'answer':a,'answer_start':start})
    return {'path':str(Path(path).resolve()),'sha256':sha(path),'rows':count,'unique_passage_question_pairs':len(questions),'unique_passages':len(passages),'answer_in_passage':supported,'first_answer_offset_correct':offset_ok,'max_context_chars':max_context,'unique_characters':len(chars),'offset_mismatch_examples':examples,'selection':'TRAIN ONLY; dev/trial excluded','readiness':'not_ready','limits':'Answer-span presence is not semantic QA validation or elementary-grade suitability; expanded vocabulary and long-context admission needed'}


def markdown(report):
    lines=['# 小学综合课程来源审计','',f"状态：**not_ready**。仅来源/内容诊断；不训练，不以行数或token认证全小学课程。",'', '|来源|行数|唯一对话|重复行|多响应问题|任务标签率|','|---|---:|---:|---:|---:|---:|']
    for name,s in report['sources'].items():
        lines.append(f"|{name}|{s.get('rows')}|{s.get('unique_dialogues','—')}|{s.get('duplicate_dialogue_rows','—')}|{s.get('questions_with_multiple_responses','—')}|{s.get('task_tag_rate','—')}|")
    lines+=['','## 主池科目与子题型','','|能力|行数|唯一对话|唯一问题|','|---|---:|---:|---:|']
    p=report['sources']['broad_train']
    for c,n in p['capability_rows'].items():lines.append(f"|{c}|{n}|{p['unique_dialogues_by_capability'][c]}|{p['unique_questions_by_capability'][c]}|")
    lines+=['','完整category/source清单与逐项风险例子见同名JSON。','','## 确认缺口与建议','']+[f'- {x}' for x in report['gaps_and_recommendations']]
    return '\n'.join(lines)+'\n'


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--source-root',type=Path,required=True);ap.add_argument('--out-prefix',type=Path,required=True);args=ap.parse_args()
    outputs=[Path(str(args.out_prefix)+'.json'),Path(str(args.out_prefix)+'.md')]
    if any(p.exists() for p in outputs):raise FileExistsError('refusing overwrite of source audit')
    r=args.source_root
    inputs={'broad_train':('data/twohour-chain-notags-v1/train.jsonl',False),'cmrc_filtered_train':('data/cmrc-filtered/v1/train.jsonl',False),
        'commonsense_train':('data/commonsense/v1/train.jsonl',False),'china_basic_30':('data/china-basic-qa-30/basic_knowledge_30.jsonl',False),
        'bnu_original':('data/essays/bnu.jsonl',True),'old_poetry_train':('data/poetry/v1/train.jsonl',False)}
    sources={}
    for name,(relative,raw) in inputs.items():
        path=r/relative
        if path.exists():sources[name]=audit_jsonl(path,raw);print(f"audited={name} rows={sources[name]['rows']}",flush=True)
    cmrc=r/'data/external/cmrc2018/cmrc2018_train.json'
    if cmrc.exists():sources['cmrc_raw_train']=audit_cmrc(cmrc)
    manifests={}
    for relative in ['data/twohour-chain-notags-v1/manifest.json','data/cmrc-filtered/v1/manifest.json','data/commonsense/v1/manifest.json','data/poetry/v1/manifest.json']:
        path=r/relative
        if path.exists():manifests[relative]={'sha256':sha(path),'content':json.loads(path.read_text(encoding='utf-8-sig'))}
    report={'schema':'elementary-course-source-audit-v1','created_at':datetime.now().astimezone().isoformat(),'readiness':'not_ready','training_started':False,'script_sha256':sha(__file__),'sources':sources,'source_manifests':manifests,
        'gaps_and_recommendations':['主池按实际内容与子题型报告；math标签不证明0..9加减及九九表覆盖，缺失组合必须补原创建题并独立重算。',
        '原始CMRC训练10142问可本地读取；旧过滤仅1523问。使用扩展词表重新准入TRAIN，不要混入DEV/TRIAL；答案包含于段落不等于问答语义/小学难度已验收。',
        '常识主池约189条，原创160训练条与中国基础30条范围有限；自然/安全/礼貌/地理/健康标签不是1至6年级完整科学/道法/地理课程地图。事实限定条件、时效与儿童适宜性仍需人工核验。',
        'BNU原始作文保留原文和题目，不沿用旧词表筛掉新字；先审重复循环、字数/数字尾巴、题文一致、年级和体裁。表面信号仅待审，不自动宣告好/坏。',
        '旧poetry/v1是随机300唐诗+300宋词+300元曲，并按诗80/10/10拆分，不能称整本唐诗三百首；新固定选本由独立诗歌任务核验。',
        '综合课程仍缺可核验的年级/学科/知识点映射与绝对验收门：识字词语/句法、现代文体、科学社会常识、作文审题、分数小数与应用题等；现有类名不能替代内容质量证据。',
        '40M字符和总行数只描述库存，不能证明课程完整或模型掌握；所有来源质量未完全审查，当前不具备开训/交付资格。']}
    outputs[0].parent.mkdir(parents=True,exist_ok=True)
    for path,text in zip(outputs,[json.dumps(report,ensure_ascii=False,indent=2)+'\n',markdown(report)]):
        with path.open('x',encoding='utf-8') as f:f.write(text)
    print(json.dumps({'outputs':[str(p) for p in outputs],'readiness':'not_ready'},ensure_ascii=False))


if __name__=='__main__':main()
