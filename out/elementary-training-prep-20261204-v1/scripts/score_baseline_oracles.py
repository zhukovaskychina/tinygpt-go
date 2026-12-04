"""Offline benchmark oracles: actual question text, never reference labels."""
import collections,json,re,sys
from pathlib import Path
from fractions import Fraction
from score_retention_math import score_prediction,derive_question,show
from course_row_contract import sha,canonical,digest
ENTITY=r'[^：，。；？\s]+?'
def judge(question):
    q=question.removesuffix('请写出推导过程。')
    tracking=None
    for pattern in (r'请问('+ENTITY+r')目前在哪儿？$',r'最后，('+ENTITY+r')留在哪个地点？$'):
        if m:=re.search(pattern,q):tracking=m;break
    relation=re.search('('+ENTITY+')比('+ENTITY+')大吗？$',q)
    location=re.search('('+ENTITY+')(?P<op>不在|在)('+ENTITY+')吗？$',q) if not relation and not tracking else None
    match=tracking or relation or location
    if match is None:raise ValueError('unsupported query: '+q)
    prefix=q[:match.start()]
    clauses=[s.strip().split('：')[-1] for s in re.split('[。；]',prefix) if s.strip()]
    edges=[];locations=[];events=[]
    for s in clauses:
        if s=='每个人只能在一个地方':continue
        if m:=re.fullmatch('('+ENTITY+')比('+ENTITY+')(大|小)',s):
            a,b,d=m.groups();edges.append((a,b) if d=='大' else (b,a));continue
        if m:=re.fullmatch('('+ENTITY+')(只能在|不在|在)('+ENTITY+')',s):
            a,op,b=m.groups();locations.append((a,op,b.split('或')));events.append(('location',a,op,b.split('或')));continue
        if m:=re.fullmatch('('+ENTITY+')(走到|拿起|放下)('+ENTITY+')',s):events.append(m.groups());continue
        if any(word in s for word in ('比','拿起','走到','放下','不在','只能在')):raise ValueError('unparsed source fact: '+s)
    if relation:
        a,b=relation.groups();nodes=set(x for e in edges for x in e)|{a,b};reach=set(edges)
        for k in nodes:
            reach|={(x,y) for x in nodes for y in nodes if (x,k) in reach and (k,y) in reach}
        if any((x,x) in reach for x in nodes):raise ValueError('contradictory comparison')
        value='是' if (a,b) in reach else '否' if (b,a) in reach else '无法确定'
        return {'kind':'size','value':value,'facts':clauses,'edges':edges,'closure':sorted(reach),'query':[a,b]}
    if tracking:
        positions={};carriers={};item=tracking[1]
        for event in events:
            if event[0]=='location':
                _,a,op,values=event
                if op!='在' or len(values)!=1:raise ValueError('unsupported tracking initial fact')
                positions[a]=values[0]
            else:
                a,op,b=event
                if op=='走到':
                    positions[a]=b
                    for obj,who in carriers.items():
                        if who==a:positions[obj]=b
                elif op=='拿起':
                    if positions.get(a)!=positions.get(b) or a not in positions:raise ValueError('invalid pickup world')
                    carriers[b]=a
                else:
                    if carriers.get(b)!=a:raise ValueError('invalid drop world')
                    positions[b]=positions[a];carriers.pop(b)
        if item not in positions:raise ValueError('missing tracking location')
        return {'kind':'tracking','value':positions[item],'facts':clauses,'positions':positions,'query':[item]}
    a,op,b=location.groups();domain={b,'__OTHER_UNMENTIONED_PLACE__'}
    for _,_,values in locations:domain.update(values)
    allowed=[]
    for candidate in domain:
        if all(who!=a or ((candidate not in values) if verb=='不在' else candidate in values) for who,verb,values in locations):allowed.append(candidate)
    if not allowed:raise ValueError('contradictory location facts')
    outcomes=[(x!=b if op=='不在' else x==b) for x in allowed]
    value='是' if all(outcomes) else '否' if not any(outcomes) else '无法确定'
    return {'kind':'location','value':value,'facts':clauses,'query':[a,op,b],'allowed':sorted(allowed),'location_facts':locations}
def final_answer(text):
    tail=text.rsplit('答案：',1)[-1].strip().rstrip('。.!！ ')
    return tail if tail in ('是','否','无法确定','厨房','卧室','客厅','书房','教室','花园') else None
def reasoning_score(question,output,observation):
    oracle=judge(question);answer=final_answer(output);correct=answer==oracle['value']
    # A direct classification is fully determined by the independent oracle.
    # Added natural-language explanations require the frozen content review.
    direct=re.fullmatch(r'(?:答案：)?(?:是|否|无法确定|厨房|卧室|客厅|书房|教室|花园)[。.!！ ]*',output) is not None
    return {'oracle':oracle,'parsed_answer':answer,'conclusion_correct':correct,'direct_answer':direct,
            'strict_stop':observation['stop'] in ('eos','newline'),'added_explanation_requires_review':bool(correct and not direct)}
def main():
    import argparse
    root=Path(__file__).resolve().parents[1]
    ap=argparse.ArgumentParser();ap.add_argument('--raw',type=Path,default=root/'baseline-six-v2/raw.jsonl');ap.add_argument('--out',type=Path,default=root/'baseline-oracles');args=ap.parse_args()
    raw=args.raw;records=[]
    for line in raw.read_text(encoding='utf-8').splitlines():
        row=json.loads(line);cap=row['dataset']
        if cap not in ('math','reasoning','cot'):continue
        q=row['messages'][0]['content'];prediction=row['predictions'][0];obs=row['generation_raw'][0]
        if cap=='math':
            result=score_prediction(q,prediction,row['messages'][1]['content'],obs)
            if result['content_correct'] is None:
                problem=derive_question(q);text=prediction.removeprefix('答案：').rstrip('。')
                mixed=re.fullmatch(r'(\d+)又(\d+)分之(\d+)',text)
                remainder=re.fullmatch(r'(\d+)余(\d+)',text)
                if mixed:
                    whole,den,num=map(int,mixed.groups());value=Fraction(whole)+Fraction(num,den)
                    passed=value==problem['value'];reason='independent mixed-number interpretation'
                elif remainder and problem['operation']=='divide':
                    quotient,rem=map(int,remainder.groups());a,b=problem['operands'];passed=(0<=rem<b and a==quotient*b+rem);reason='independent Euclidean division identity'
                elif problem['operation']=='compare' and re.fullmatch(r'(?:案：)?\d+',text):passed=False;reason='bare unrelated integer does not answer a comparison'
                elif re.fullmatch(r'[\d.余]+',text):passed=False;reason='malformed numerical expression cannot denote the requested result'
                else:passed=None;reason='manual review required; unresolved response is not a student zero'
                result['content_correct']=passed;result['unit_complete_correct']=passed;result['strict_content_correct']=passed and result['strict_stop'] if passed is not None else None
                result['independent_review_resolution']=reason;result['status']='resolved_by_independent_arithmetic_check' if passed is not None else 'unscorable_review'
        else:
            result=reasoning_score(q,prediction,obs)
            gold=final_answer(row['messages'][1]['content'])
            if gold!=result['oracle']['value']:raise ValueError('source reference disagrees with independent oracle '+cap+str(row['index']))
        records.append({'capability':cap,'index':row['index'],'question':q,'prediction':prediction,'source_row_sha256':digest(row),'score':result})
    out=args.out;out.mkdir()
    (out/'cases.jsonl').write_text(''.join(canonical(r)+'\n' for r in records),encoding='utf-8')
    summary={cap:{'rows':sum(r['capability']==cap for r in records),'content_correct' if cap=='math' else 'conclusion_correct':sum(r['score']['content_correct' if cap=='math' else 'conclusion_correct'] is True for r in records if r['capability']==cap)} for cap in ('math','reasoning','cot')}
    (out/'summary.json').write_text(json.dumps({'source_sha256':sha(raw),'scores':summary,'deployment':False},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(canonical(summary))
if __name__=='__main__':main()
