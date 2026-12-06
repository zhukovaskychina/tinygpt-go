#!/usr/bin/env python3
"""Independent OFFLINE rational scoring of the 100 opened retention cases.

Closed question/result grammars only. Never expose this oracle to the student,
route runtime prompts to it, or call the set an unseen/full-school benchmark.
"""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_CASES=ROOT/'out/balanced-course-training-20261203/eval-contract-v2/math.generalization.jsonl'
FROZEN_MATH100_SHA='a508a93517937b362c49a001111e0093ad57329465a4382f88075defbe227060'
TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
NUMBER=r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)'
UNITS={'元':'元','块钱':'元','块':'元','页':'页','本':'本','个':'个','米':'米','厘米':'厘米','平方米':'平方米','平方厘米':'平方厘米','平方单位':'平方单位'}


class UnsupportedQuestion(ValueError):pass
class UnsupportedPrediction(ValueError):pass


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def show(value):return str(value.numerator) if isinstance(value,Fraction) and value.denominator==1 else str(value)
def read_jsonl(path):return [json.loads(s) for s in Path(path).read_text(encoding='utf-8-sig').splitlines() if s.strip()]


def derive_question(question):
    """Only question text is read. No reference answer/metadata is available."""
    patterns=[
      ('integer_add',r'请计算(\d+)加(\d+)。','add',None),
      ('multiply',r'请计算(\d+)乘(\d+)。','multiply',None),
      ('division',r'请计算(\d+)除以(\d+)。','divide',None),
      ('decimal_add',r'请计算(\d+\.\d+)加(\d+\.\d+)。','add',None),
      ('fraction_add',r'请计算(\d+)分之(\d+)加(\d+)分之(\d+)。','fraction_add',None),
      ('linear_x_instruction',r'请解方程。x加(\d+)等于(\d+)，求x。','solve_x',None),
      ('rectangle_area',r'长方形长(\d+)宽(\d+)，面积是多少？','multiply',None),
      ('parallelogram_area',r'平行四边形底(\d+)高(\d+)，面积是多少？','multiply',None),
      ('book_total_price',r'小明有一本(\d+)元的书，买了(\d+)本，一共多少元？','multiply','元'),
      ('remaining_pages',r'一本书(\d+)页，已经读了(\d+)页，还剩多少页？','subtract','页'),
      ('comparison',r'请比较(\d+)和(\d+)的大小。','compare',None),
      ('add_rewrite_together',r'把(\d+)和(\d+)加起来是多少？','add',None),
      ('add_rewrite_sum',r'请计算(\d+)加(\d+)的和。','add',None),
      ('linear_x_question',r'x加(\d+)等于(\d+)，x是多少？','solve_x',None)]
    for family,pattern,operation,unit in patterns:
        match=re.fullmatch(pattern,question)
        if not match:continue
        values=[Fraction(v) for v in match.groups()]
        if operation=='fraction_add':
            d1,n1,d2,n2=values
            if not d1 or not d2:raise UnsupportedQuestion('zero denominator in source question')
            value=n1/d1+n2/d2
        else:
            a,b=values
            if operation=='add':value=a+b
            elif operation=='multiply':value=a*b
            elif operation=='subtract':value=a-b
            elif operation=='solve_x':value=b-a
            elif operation=='divide':
                if not b:raise UnsupportedQuestion('zero divisor in source question')
                value=a/b
            else:value='大于' if a>b else '小于' if a<b else '等于'
        return dict(family=family,operation=operation,value=value,expected_unit=unit,operands=values,
                    variable='x' if operation=='solve_x' else None,
                    question=question,question_sha256=hashlib.sha256(question.encode()).hexdigest())
    raise UnsupportedQuestion('question outside the 14 explicit retention grammars')


def expression_text(text):
    text=re.sub(r'(\d+)\s*分之\s*([+-]?\d+)',lambda m:'('+m[2]+'/'+m[1]+')',text)
    return text.translate(str.maketrans({'×':'*','÷':'/','−':'-','－':'-','＋':'+','（':'(','）':')','X':'x'})).replace('乘以','*').replace('除以','/').replace('乘','*').replace('加','+').replace('减','-')


class Expression:
    """Bounded recursive descent with exact Fraction literals; no eval/float."""
    def __init__(self,text,x=None):
        text=expression_text(text)
        if len(text)>4096:raise UnsupportedPrediction('expression exceeds parser bound')
        self.tokens=[];position=0;self.x=x
        for match in re.finditer(r'\d+(?:\.\d+)?|\.\d+|x|[()+*/-]',text):
            if text[position:match.start()].strip():raise UnsupportedPrediction('unknown expression text')
            self.tokens.append(match[0]);position=match.end()
        if text[position:].strip() or not self.tokens or len(self.tokens)>512:raise UnsupportedPrediction('unsupported expression syntax')
        self.i=0
    def value(self):
        value=self.add(0)
        if self.i!=len(self.tokens):raise UnsupportedPrediction('extra expression tokens')
        return value
    def add(self,depth):
        value=self.product(depth)
        while self.i<len(self.tokens) and self.tokens[self.i] in ('+','-'):
            op=self.tokens[self.i];self.i+=1;other=self.product(depth);value=value+other if op=='+' else value-other
        return value
    def product(self,depth):
        value=self.atom(depth)
        while self.i<len(self.tokens) and self.tokens[self.i] in ('*','/'):
            op=self.tokens[self.i];self.i+=1;other=self.atom(depth);value=value*other if op=='*' else value/other
        return value
    def atom(self,depth):
        if depth>32 or self.i>=len(self.tokens):raise UnsupportedPrediction('incomplete/deep expression')
        token=self.tokens[self.i];self.i+=1
        if token in ('+','-'):
            value=self.atom(depth+1);return value if token=='+' else -value
        if token=='(':
            value=self.add(depth+1)
            if self.i>=len(self.tokens) or self.tokens[self.i]!=')':raise UnsupportedPrediction('unclosed expression')
            self.i+=1;return value
        if token=='x':
            if self.x is None:raise UnsupportedPrediction('unbound variable')
            return self.x
        if not re.fullmatch(r'\d+(?:\.\d+)?|\.\d+',token) or len(token)>30:raise UnsupportedPrediction('unsupported numeric literal')
        return Fraction(token)


def atomic_result(text):
    text=text.strip()
    if len(text)>256:raise UnsupportedPrediction('result literal exceeds closed grammar bound')
    if re.fullmatch(NUMBER,text):return Fraction(text)
    if match:=re.fullmatch(r'('+NUMBER+r')\s*/\s*('+NUMBER+r')',text):return Fraction(match[1])/Fraction(match[2])
    if match:=re.fullmatch(r'(\d+)\s*分之\s*('+NUMBER+r')',text):return Fraction(match[2])/Fraction(match[1])
    raise UnsupportedPrediction('result is not a single integer/rational/finite decimal')


def split_unit(text):
    names='|'.join(map(re.escape,sorted(UNITS,key=len,reverse=True)))
    if match:=re.fullmatch(r'(.*?)\s*[（(]\s*('+names+r')\s*[)）]',text):return match[1].strip(),UNITS[match[2]]
    if match:=re.fullmatch(r'(.*?)\s*('+names+r')',text):return match[1].strip(),UNITS[match[2]]
    return text.strip(),None


def comparison_result(text,problem):
    direct={'大于':'大于','小于':'小于','等于':'等于','>':'大于','<':'小于','=':'等于'}
    if text in direct:return direct[text],True
    pattern=r'('+NUMBER+r')\s*(大于|小于|等于|>|<|=)\s*('+NUMBER+r')'
    match=re.fullmatch(pattern,text)
    if not match:
        match=re.fullmatch(r'('+NUMBER+r')比('+NUMBER+r')(大|小|相等)',text)
        if match:left,right,word=match.groups();relation={'大':'大于','小':'小于','相等':'等于'}[word]
        else:raise UnsupportedPrediction('comparison needs a relation or exactly the requested two operands')
    else:left,word,right=match.groups();relation=direct[word]
    left,right=Fraction(left),Fraction(right);a,b=problem['operands'];bound=sorted((left,right))==sorted((a,b))
    if (left,right)==(b,a) and a!=b:relation={'大于':'小于','小于':'大于','等于':'等于'}[relation]
    return relation,bound


def unwrap(clause,problem):
    final=('所以答案是','因此答案是','所以答案为','因此答案为','答案：','答案:','答案=','答：','答:','答案是','答案为','结果是','结果为','结果：','结果:','所以','因此')
    context=()
    if problem['expected_unit']=='元':context=('一共要付','一共需要','总价是','总价为','总价：','一共是','一共','共需','共','应付')
    elif problem['expected_unit']=='页':context=('还剩下','还剩','剩下','剩余')
    elif problem['family'].endswith('_area'):context=('面积是','面积为','面积：','面积:')
    elif problem['variable']:context=('解得','可得')
    for prefix in final+context:
        if clause.startswith(prefix):return clause[len(prefix):].strip(),True
    for prefix in ('先计算：','再计算：','计算：','计算:','先算','再算','因为'):
        if clause.startswith(prefix):return clause[len(prefix):].strip(),False
    return clause,False


def parse_prediction(problem,prediction):
    text=prediction.strip().replace('＝','=')
    if text.endswith(('.', '！','!')):text=text[:-1].rstrip()
    clauses=[part.strip() for part in re.split(r'[。；;，,\n]+',text) if part.strip()]
    equations=[];candidates=[];unknown=[];invalid_math=[]
    for index,clause in enumerate(clauses):
        body,explicit=unwrap(clause,problem)
        if not body:
            if clause in ('所以','因此'):continue
            unknown.append('empty explicit result');continue
        if problem['operation']=='compare':
            try:value,bound=comparison_result(body,problem)
            except UnsupportedPrediction as exc:unknown.append(str(exc));continue
            candidates.append(dict(value=value,unit=None,index=index,explicit=explicit,kind='comparison',comparison_binding=bound));continue
        parts=body.split('=')
        if len(parts)>1:
            unit_parts=[split_unit(part.strip()) for part in parts]
            clean=[part for part,_ in unit_parts]
            try:
                values=[Expression(part,problem['value'] if problem['variable'] else None).value() for part in clean]
                correct=all(a==b for a,b in zip(values,values[1:]))
                equations.append(dict(text=clause,values=[show(v) for v in values],correct=correct,units=[u for _,u in unit_parts]))
            except ZeroDivisionError:
                equations.append(dict(text=clause,values=None,correct=False,error='division_by_zero'));invalid_math.append('division_by_zero');continue
            except UnsupportedPrediction as exc:unknown.append(str(exc));continue
            # Echoing the unsolved x equation does not answer x.
            if problem['variable'] and clean[0].lower()!='x':
                if explicit:unknown.append('no explicit solution value for x')
                continue
            try:value=atomic_result(clean[-1])
            except ZeroDivisionError:invalid_math.append('division_by_zero');continue
            except UnsupportedPrediction:
                if explicit:unknown.append('equation result was not reduced to supported result syntax')
                continue
            candidates.append(dict(value=value,unit=unit_parts[-1][1],index=index,explicit=explicit,
                                   kind='variable_assignment' if problem['variable'] else 'equation'))
        else:
            clean,unit=split_unit(body)
            try:value=atomic_result(clean)
            except ZeroDivisionError:invalid_math.append('division_by_zero');continue
            except UnsupportedPrediction as exc:unknown.append(str(exc));continue
            candidates.append(dict(value=value,unit=unit,index=index,explicit=explicit,kind='atom'))
    chosen=None;explicit=[c for c in candidates if c['explicit']]
    if len(explicit)==1:
        chosen=explicit[0]
        if any(c['kind']=='atom' and c is not chosen for c in candidates):unknown.append('unbound extra bare numeric result')
    elif len(explicit)>1:unknown.append('ambiguous multiple explicit answers')
    else:
        primary=[c for c in candidates if c['kind'] in ('atom','variable_assignment','comparison')]
        if len(primary)==1 and primary[0]['index']==len(clauses)-1:chosen=primary[0]
        elif len(primary)>1:unknown.append('ambiguous multiple bare results')
        elif not primary and candidates and not problem['variable']:chosen=candidates[-1]
    if chosen is None and not invalid_math:unknown.append('no unambiguous supported result')
    return chosen,equations,unknown,invalid_math


def observed_stop(observed):
    if observed is None:return None,'not supplied'
    if observed.get('not_generated') is True:return False,'not generated because history contract failed'
    stop=observed.get('stop',observed.get('stop_reason'));count=observed.get('tokens');limit=observed.get('effective_limit')
    if stop not in ('eos','newline','length_cap','length','input_contract_violation'):return None,'unsupported/missing observed stop'
    if stop=='input_contract_violation':return False,'observed input contract failure'
    if type(count)!=int or count<0 or type(limit)!=int or limit<1:return None,'observed token count/limit missing'
    if stop in ('eos','newline'):
        return (True,'observed '+stop) if count<limit else (None,'stop contradicts token limit')
    return (False,'observed cap') if count==limit else (None,'cap contradicts token count')


def score_prediction(question,prediction,gold_reference=None,observed=None):
    problem=derive_question(question)
    if not isinstance(prediction,str):raise TypeError('prediction must be original observed text')
    stop,stop_note=observed_stop(observed)
    contract_errors=[]
    if any(tag in prediction for tag in TAGS):contract_errors.append('model_task_marker')
    if not prediction.strip():contract_errors.append('empty_output')
    chosen,equations,unknown,invalid=parse_prediction(problem,prediction) if not contract_errors else (None,[],['model input/output contract violation'],[])
    value_correct=None if chosen is None else chosen['value']==problem['value'] and chosen.get('comparison_binding',True)
    if invalid and chosen is None:value_correct=False
    unit=chosen['unit'] if chosen is not None else None;missing=bool(problem['expected_unit'] and unit is None)
    unit_correct=(unit==problem['expected_unit']) if unit is not None else (None if problem['expected_unit'] else True)
    if unit=='平方单位' and problem['family'].endswith('_area'):unit_correct=True
    for equation in equations:
        for annotation in equation.get('units',[]):
            if annotation is not None and annotation!=problem['expected_unit'] and not (annotation=='平方单位' and problem['family'].endswith('_area')):
                unit_correct=False
    equations_correct=not invalid and all(e['correct'] for e in equations)
    content=None if unknown or contract_errors else bool(value_correct and equations_correct and unit_correct is not False)
    strict=False if contract_errors or stop is False or content is False else (content if stop is True else None)
    return dict(status='student_contract_violation' if contract_errors else 'unscorable_review' if unknown else 'scorable',
      family=problem['family'],question_sha256=problem['question_sha256'],expected_value=show(problem['value']),
      raw_prediction=prediction,parsed_value=show(chosen['value']) if chosen else None,value_correct=value_correct,
      explicit_equations=equations,equations_correct=equations_correct,explicit_equations_present=bool(equations),
      expected_unit=problem['expected_unit'],observed_unit=unit,unit_binding_correct=unit_correct,missing_unit=missing,
      unit_complete_correct=content and not missing if content is not None else None,
      content_correct=content,strict_reference_exact=prediction==gold_reference if gold_reference is not None else None,
      strict_stop=stop,observed_stop_evidence=observed,stop_note=stop_note,strict_content_correct=strict,
      model_contract_errors=contract_errors,review_reasons=unknown,invalid_math=invalid,
      unit_policy='Missing source-required unit is reported separately; wrong explicit units fail content. Bare original gold remains numerically valid, not a complete-unit answer.')


def audit_cases(path=DEFAULT_CASES,expected_rows=100):
    path=Path(path);rows=read_jsonl(path)
    if len(rows)!=expected_rows:raise ValueError('unexpected frozen retention case count')
    records=[];issues=[];families=Counter();verified=warnings=0
    for index,row in enumerate(rows):
        if [m['role'] for m in row.get('messages',[])]!=['user','assistant']:raise ValueError('single-turn retention math cases required')
        question,gold=(m['content'] for m in row['messages']);case_hash=digest(row)
        try:
            derived=derive_question(question);score=score_prediction(question,gold,gold_reference=gold)
            families[derived['family']]+=1;valid=score['content_correct'] is True
            verified+=valid;warnings+=bool(score['missing_unit'])
            record=dict(index=index,case_sha256=case_hash,question=question,gold_reference=gold,derived_value=show(derived['value']),
                        family=derived['family'],gold_verified=valid,gold_score=score)
            if not valid:issues.append(dict(index=index,case_sha256=case_hash,kind='gold_not_independently_verified',question=question,gold=gold,derived=show(derived['value']),score=score))
        except UnsupportedQuestion as exc:
            record=dict(index=index,case_sha256=case_hash,question=question,gold_reference=gold,gold_verified=False,error=str(exc))
            issues.append(dict(index=index,case_sha256=case_hash,kind='unsupported_question',error=str(exc)))
        records.append(record)
    source_sha=sha(path);frozen_match=source_sha==FROZEN_MATH100_SHA
    return dict(schema='opened-retention-math-oracle-v1',source=str(path),source_sha256=source_sha,rows=len(rows),
      preregistered_math100_sha256=FROZEN_MATH100_SHA,matches_preregistered_math100=frozen_match,
      case_manifest_sha256=digest([r['case_sha256'] for r in records]),gold_verified=verified,gold_issues=issues,
      gold_missing_unit_warnings=warnings,question_families=dict(families),cases=records,
      evaluator_sha256=sha(__file__),scope='14 explicit question families in the opened historical retention first100; not blind or all elementary mathematics.' if frozen_match else 'Different source/fixture version: no automatic claim of matching the preregistered opened math100 panel.',
      runtime_use_forbidden=True,source_modified=False)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--cases',type=Path,default=DEFAULT_CASES)
    ap.add_argument('--raw',type=Path);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=False);audit=audit_cases(args.cases)
    (args.out/'gold-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if not args.raw:print(dumps({k:v for k,v in audit.items() if k!='cases'}));return
    if not audit['matches_preregistered_math100']:raise ValueError('raw retention scoring requires the exact preregistered panel; audit a corrected new version separately')
    rows=read_jsonl(args.cases);raw=[r for r in read_jsonl(args.raw) if r.get('dataset')=='math']
    if len(raw)!=100 or {r.get('index') for r in raw}!=set(range(100)):raise ValueError('raw math100 unique/indexed panel required')
    results=[]
    for actual in sorted(raw,key=lambda r:r['index']):
        index=actual['index'];case=rows[index]
        if actual.get('task_labels')!='strip':raise ValueError('historical keep is diagnostic only, not a current retention pass')
        if actual['messages']!=case['messages']:raise ValueError('raw case does not match frozen retention panel')
        if len(actual.get('generation_raw',[]))!=1:raise ValueError('one original observed generation required')
        observed=actual['generation_raw'][0]
        if not isinstance(observed.get('text'),str):
            result=dict(status='not_generated',content_correct=None,strict_content_correct=False,reason='raw model text unavailable')
        else:result=score_prediction(case['messages'][0]['content'],observed['text'],case['messages'][1]['content'],observed)
        results.append(dict(index=index,case_sha256=digest(case),**result))
    with (args.out/'results.jsonl').open('x',encoding='utf-8') as f:
        for row in results:f.write(dumps(row)+'\n')
    scorable=sum(r.get('content_correct') is not None for r in results)
    report=dict(rows=100,scorable=scorable,unscorable_review=100-scorable,
      known_content_correct=sum(r.get('content_correct') is True for r in results),
      content_pass_pct=100*sum(r.get('content_correct') is True for r in results)/len(results) if scorable==len(results) else None,
      strict_known_cases=sum(r.get('strict_content_correct') is not None for r in results),
      known_strict_pass=sum(r.get('strict_content_correct') is True for r in results),
      source_cases_sha256=sha(args.cases),source_raw_sha256=sha(args.raw),gold_issues=audit['gold_issues'],
      scope=audit['scope'],runtime_use_forbidden=True,model_inference_performed=False)
    (args.out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dumps(report))


if __name__=='__main__':main()
