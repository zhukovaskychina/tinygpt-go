"""Add checkable explanations to three existing direct-only math families."""
from collections import Counter
import json,re
from prepare import ROOT,REPO,dumps,sha,writer,now
from validate_rule_expansion import exact,text_math
def validate(r):
    question,reply=[m['content'] for m in r['messages']]
    match=re.fullmatch(r'比较(.+)和(.+)的大小，请先求前者减后者的差，再写答案。',question)
    if match:
        a,b=match.groups();difference=exact(a)-exact(b);relation='大于' if difference>0 else '小于' if difference<0 else '等于'
        sign='正数' if difference>0 else '负数' if difference<0 else '零'
        if reply!=f'差值：({a})-({b})={difference}；差值是{sign}；答案：{relation}':raise ValueError('incorrect comparison derivation')
        return
    match=re.fullmatch(r'把(\d+)个物品每(\d+)个分成一组，能分几组，还余几个？请写出乘法验算，最后写商和余数。',question)
    if not match:raise ValueError('unparsed explained prompt')
    a,b=map(int,match.groups());q,remainder=divmod(a,b)
    expected=f'{b}×{q}+{remainder}={a}；余数{remainder}小于除数{b}；答案：商{q}，余数{remainder}'
    if reply!=expected or not 0<=remainder<b:raise ValueError('incorrect remainder explanation')
def main():
    out=ROOT/'comparison-remainder';out.mkdir(exist_ok=False);source=REPO/'data/rule-expansion-v1/inventory-v2/math.train.jsonl';source_sha=sha(source);rows=[];counts=Counter();seen=set()
    for line_no,line in enumerate(source.open(encoding='utf-8'),1):
        old=json.loads(line);family=old['category']
        if family not in ('remainder','integer-compare','fraction-compare') or counts[family]>=1000:continue
        original=old['messages'][0]['content'];derived=text_math(original)
        if family=='remainder':
            _,a,b=derived['fact'].split(':');a,b=int(a),int(b);q,rem=divmod(a,b)
            prompt=f'把{a}个物品每{b}个分成一组，能分几组，还余几个？请写出乘法验算，最后写商和余数。';answer=f'{b}×{q}+{rem}={a}；余数{rem}小于除数{b}；答案：商{q}，余数{rem}'
        else:
            original=re.sub(r'题纸编号\d+，这个编号不参与计算。','',original)
            match=re.fullmatch(r'比较(.+)和(.+)，前者是大于、小于还是等于后者？只回答关系。',original) or re.fullmatch(r'(.+)与(.+)相比是什么关系？请回答大于、小于或等于。',original)
            a,b=match.groups();diff=exact(a)-exact(b);relation='大于' if diff>0 else '小于' if diff<0 else '等于';sign='正数' if diff>0 else '负数' if diff<0 else '零'
            prompt=f'比较{a}和{b}的大小，请先求前者减后者的差，再写答案。';answer=f'差值：({a})-({b})={diff}；差值是{sign}；答案：{relation}'
            if relation!=derived['value']:raise AssertionError('source comparison mismatch')
        if prompt in seen:continue
        seen.add(prompt);counts[family]+=1
        r={**old,'id':old['id']+':explained','messages':[{'role':'user','content':prompt},{'role':'assistant','content':answer}],'answer':answer.split('答案：')[-1],'metadata':{**old['metadata'],'format':'short-explanation','source_file':str(source),'source_sha256':source_sha,'source_line':line_no,'new_target_same_existing_fact':True},'training_ready':False,'deployment':False}
        validate(r);rows.append(r)
        if len(counts)==3 and all(n==1000 for n in counts.values()):break
    if len(rows)!=3000:raise ValueError('comparison/remainder coverage incomplete')
    report=writer(out/'explained-comparison-remainder.jsonl',rows)
    report.update(finished_at=now(),same_source_facts_not_new_independent_facts=True,keep_math_pool=True,training_ready=False,deployment=False)
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');print(dumps(report))
if __name__=='__main__':main()
