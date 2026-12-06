"""Independent text parser: no import of generator or oracle metadata."""
import re


def verify(row):
    question=row['messages'][0]['content'];reply=row['messages'][-1]['content']
    if question.startswith('每个人只能在一个地方。'):
        evidence,query=question.split('问题：',1)
        query=re.match(r'(.+?)在(.+?)吗？',query)
        if query is None:raise ValueError('unrecognized location question')
        who,place=query.groups();positive={};excluded={}
        for fact in evidence.split('。')[1:]:
            if not fact:continue
            negative=re.fullmatch(r'(.+?)不在(.+)',fact)
            if negative:
                name,where=negative.groups();excluded.setdefault(name,set()).add(where);continue
            known=re.fullmatch(r'(.+?)在(.+)',fact)
            if not known:raise ValueError('unsupported location fact')
            name,places=known.groups();positive[name]=set(places.split('或'))
        options=positive.get(who)
        if options is not None:answer='否' if place not in options else '是' if len(options)==1 else '无法确定'
        else:answer='否' if place in excluded.get(who,set()) else '无法确定'
        family='location'
    elif question.startswith('只根据记录判断物品的位置。'):
        evidence,query=question.split('请问',1);name=re.match(r'(.+?)目前在哪儿？',query)
        if name is None:raise ValueError('unrecognized tracking question')
        places={};held={}
        for fact in evidence.split('。')[1:]:
            if not fact:continue
            event=re.fullmatch(r'(.+?)(拿起|放下|走到|在)(.+)',fact)
            if not event:raise ValueError('unsupported tracking fact')
            actor,operation,value=event.groups()
            if operation=='在':places[actor]=value
            elif operation=='拿起':
                if places.get(actor)!=places.get(value):raise ValueError('impossible pickup')
                held[value]=actor
            elif operation=='走到':
                places[actor]=value
                for obj,owner in held.items():
                    if owner==actor:places[obj]=value
            else:
                if held.get(value)!=actor:raise ValueError('impossible drop')
                del held[value]
        answer=places.get(name[1],'无法确定');family='tracking'
    else:raise ValueError('unsupported question')
    observed=reply.rsplit('答案：',1)[-1].rstrip('。')
    if observed!=answer:raise ValueError(f'wrong answer: {observed!r}, actual {answer!r}')
    if '依据：' in reply:
        stated=reply.split('依据：',1)[1].rsplit('；答案：',1)[0].split('；')
        if any(fact+'。' not in evidence for fact in stated):raise ValueError('invented proof premise')
    return dict(answer=answer,family=family)
