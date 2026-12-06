"""Missing direct/proof location and object-state views; offline only."""
import hashlib
import random

PLACES=('教室','书房','花园','厨房','卧室','客厅','操场','公园')
OBJECTS=('白球','灰球','苹果','积木','杯子','香蕉','铅笔','书包')


def scene_rows(index,split,family):
    prefix={'train':'林','opened-dev':'苏','sealed':'周'}[split]
    rng=random.Random(20261204+index*31+sum(map(ord,split+family)))
    suffixes=[a+b for a in '明安平文青志乐宇' for b in '山海松竹兰梅雪风']
    people=[prefix+x for x in rng.sample(suffixes,4)]
    a,b,c,d=rng.sample(PLACES,4)
    if family=='location':
        p,q,t=people[:3]
        facts=[f'{p}在{a}',f'{q}不在{d}',f'{t}在{b}或{c}']
        rng.shuffle(facts)
        queries=[(p,a,'是'),(p,b,'否'),(t,rng.choice((b,c)),'无法确定')]
        if index%3==1:queries=[(p,a,'是'),(q,d,'否'),(q,a,'无法确定')]
        if index%3==2:queries=[(p,a,'是'),(t,a,'否'),(t,rng.choice((b,c)),'无法确定')]
        header='每个人只能在一个地方。'
    elif family=='tracking':
        p,q=people[:2];obj,other=rng.sample(OBJECTS,2)
        facts=[f'{p}在{a}',f'{obj}在{a}',f'{q}在{d}',f'{other}在{d}',f'{p}拿起{obj}',f'{p}走到{b}']
        if index%2:facts += [f'{p}放下{obj}']
        facts += [f'{p}走到{c}']
        queries=[(obj,None,b if index%2 else c)]
        header='只根据记录判断物品的位置。'
    else:raise ValueError(family)
    parent=f'repair-scenes-v1:{split}:{family}:{index}'
    result=[]
    for query_index,(entity,place,answer) in enumerate(queries):
        query=f'问题：{entity}在{place}吗？' if family=='location' else f'请问{entity}目前在哪儿？'
        for mode in ('direct','proof'):
            question=header+'。'.join(facts)+'。'+query
            question+=('只回答是、否或无法确定。' if family=='location' else '只回答地点。') if mode=='direct' else '请给出依据，再写答案。'
            output=answer if mode=='direct' else '依据：'+'；'.join(facts)+'；答案：'+answer+'。'
            cap='reasoning' if mode=='direct' else 'cot'
            row=dict(id=f'{parent}:{query_index}:{mode}',schema='tinygpt-course-row-v1',capability=cap,
                subject='reasoning',category='repair-'+family,format=mode,answer=answer,
                source_document_id=parent,fact_id=parent,split=split,source_origin_class='new',
                messages=[dict(role='user',content=question),dict(role='assistant',content=output)],
                metadata=dict(entities=people,critical_values=people+list(PLACES)+list(OBJECTS),offline_family=family,synthetic=True,teacher_generated=False),
                quality_status='programmatically-verified-actual-text',training_ready=False,deployment=False)
            start=0 if mode=='direct' else output.rindex('答案：')+3
            row['answer_spans']=[dict(message_index=1,start=start,end=start+len(answer))]
            result.append(row)
    return result
