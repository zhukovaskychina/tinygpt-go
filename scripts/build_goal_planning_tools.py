"""Natural-goal arithmetic tool curriculum, offline only; never runtime task routing."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
from build_planning_tools import adapt_wire,restore_wire,NAMES


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
FAMILIES=('remaining','one_total','two_totals','extra_cost','gift_remaining','missing_price','correct_price','missing_quantity')
ITEMS=(('本子','本'),('练习册','本'),('彩纸','张'),('铅笔','支'),('橡皮','块'),('故事书','本'),('书签','张'),('彩笔','盒'))
ALIASES={'multiply':('multiply','product','money_times'),'subtract':('subtract','difference','money_left'),'add':('add','sum','money_sum')}
PARAMS={'multiply':(('a','b'),('quantity','unit_price'),('left','right')),
        'subtract':(('a','b'),('budget','cost'),('minuend','subtrahend')),
        'add':(('a','b'),('first','second'),('left','right'))}
PROTOCOL={'call':'{"call_id":"c1","name":"工具名称","arguments":{}}','parameters':'所有参数必填且不许额外键',
  'use':'需要计算时使用适用工具；信息不全先问清；不能调用不存在的工具','final':'计算完成后自然中文答复并EOS','environment':'离线模拟，无外部操作'}


def schemas(seed):
    rng=random.Random(seed);result=[];mapping={}
    for kind in ALIASES:
        name=rng.choice(ALIASES[kind]);a,b=rng.choice(PARAMS[kind]);verb={'multiply':'乘','subtract':'减','add':'加'}[kind]
        desc=f'计算{a}{verb}{b}，返回整数结果。' if rng.randrange(2)==0 else f'返回{a}{verb}{b}的整数结果。'
        result.append({'name':name,'description':desc,'parameters':{a:'integer',b:'integer'}});mapping[kind]=(name,a,b)
    rng.shuffle(result);return result,mapping


def make_scene(index,split,family,primary=False):
    offset={'train':0,'opened-dev':100000,'sealed':200000}[split];uid=offset+index;rng=random.Random(125971+uid*31)
    student=rng.choice(NAMES[split]);item,unit=rng.choice(ITEMS);qty=rng.randint(1,16);price=rng.randint(1,40);qty2=rng.randint(1,12);price2=rng.randint(1,30)
    extra=rng.randint(1,45);gift=rng.randint(1,70);budget=qty*price+extra+rng.randint(1,80);old_price=price+rng.randint(1,5)
    if primary:budget,qty,price,item,unit=20,3,4,'本子','本'
    prefix=f'我是{student}。';preface=[];plan=[];facts={'family':family,'item':item,'unit':unit}
    if family=='remaining':
        q=prefix+f'我有{budget}元，买{qty}{unit}每{unit}{price}元的{item}，还剩多少钱？'
        plan=[('multiply',qty,price),('subtract',budget,qty*price)];final=f'还剩{budget-qty*price}元。';facts.update(budget=budget,quantity=qty,unit_price=price)
    elif family=='one_total':
        q=prefix+f'我想买{qty}{unit}{item}，每{unit}{price}元，一共要付多少钱？'
        plan=[('multiply',qty,price)];final=f'一共要付{qty*price}元。';facts.update(quantity=qty,unit_price=price)
    elif family=='two_totals':
        q=prefix+f'买{qty}{unit}{item}，每{unit}{price}元，再买{qty2}本每本{price2}元的图画册，一共要付多少钱？'
        plan=[('multiply',qty,price),('multiply',qty2,price2),('add',qty*price,qty2*price2)]
        final=f'一共要付{qty*price+qty2*price2}元。';facts.update(quantity=qty,unit_price=price,second_quantity=qty2,second_unit_price=price2)
    elif family=='extra_cost':
        q=prefix+f'我有{budget}元，买{qty}{unit}每{unit}{price}元的{item}，另外花{extra}元买一个文件袋，还剩多少钱？'
        plan=[('multiply',qty,price),('add',qty*price,extra),('subtract',budget,qty*price+extra)]
        final=f'还剩{budget-qty*price-extra}元。';facts.update(budget=budget,quantity=qty,unit_price=price,extra_cost=extra)
    elif family=='gift_remaining':
        q=prefix+f'我原有{budget}元，又收到长辈给的{gift}元，买文具花了{extra}元，现在还有多少钱？'
        plan=[('add',budget,gift),('subtract',budget+gift,extra)];final=f'现在还有{budget+gift-extra}元。';facts.update(budget=budget,gift=gift,spent=extra)
    elif family=='missing_price':
        q=prefix+f'我有{budget}元，想买{qty}{unit}{item}，买完还剩多少钱？'
        preface=[('assistant',f'每{unit}{item}多少元？'),('user',f'每{unit}{price}元。')]
        plan=[('multiply',qty,price),('subtract',budget,qty*price)];final=f'还剩{budget-qty*price}元。';facts.update(budget=budget,quantity=qty,unit_price=price)
    elif family=='correct_price':
        q=prefix+f'我有{budget}元，想买{qty}{unit}{item}，听说每{unit}{old_price}元，不过等一下，我还要确认单价。'
        preface=[('assistant','好的，我等你确认单价。'),('user',f'刚才的单价说错了，每{unit}其实是{price}元。买完还剩多少钱？')]
        plan=[('multiply',qty,price),('subtract',budget,qty*price)];final=f'还剩{budget-qty*price}元。';facts.update(budget=budget,quantity=qty,unit_price=price,original_unit_price=old_price)
    elif family=='missing_quantity':
        q=prefix+f'我有{budget}元，{item}每{unit}{price}元，买完还剩多少钱？'
        preface=[('assistant',f'你想买几{unit}{item}？'),('user',f'我想买{qty}{unit}。')]
        plan=[('multiply',qty,price),('subtract',budget,qty*price)];final=f'还剩{budget-qty*price}元。';facts.update(budget=budget,quantity=qty,unit_price=price)
    else:raise ValueError(family)
    tool_schemas,mapping=schemas(uid+378)
    wire=[{'role':'system','content':dumps({'tools':tool_schemas,'protocol':PROTOCOL})},{'role':'user','content':q}]
    wire.extend({'role':role,'content':content} for role,content in preface);trace=[]
    for i,(kind,a,b) in enumerate(plan,1):
        name,left,right=mapping[kind];arguments={left:a,right:b};value=a*b if kind=='multiply' else a-b if kind=='subtract' else a+b
        call_id=f'c{i}';result={'ok':True,'value':value}
        wire.extend([{'role':'assistant','content':dumps({'call_id':call_id,'name':name,'arguments':arguments})},
                     {'role':'tool','name':name,'tool_call_id':call_id,'content':dumps(result)}]);trace.append({'operation':kind,'operands':[a,b],'arguments':arguments,'result':result})
    wire.append({'role':'assistant','content':final});messages,adapter=adapt_wire(wire)
    if restore_wire(messages,adapter)!=wire:raise AssertionError('lossy adapter')
    if any(t in m['content'] for m in wire for t in TAGS) or any(t in m['content'] for m in messages for t in TAGS):raise ValueError('task label anywhere in model input/output')
    document=f'goal-document-{split}-{uid:06d}';scene=f'goal-scene-{split}-{uid:06d}'
    return {'id':scene,'scene_id':scene,'document_id':document,'source_document_id':document,'fact_id':'goal-fact-'+digest(facts),
      'split':split,'capability':'tools','subject':'tools','category':'goal-planning-'+family,'family':family,
      'source':'project-original-natural-goal-simulated-calculation','natural_user_input':q,'tool_schemas':tool_schemas,
      'wire_messages':wire,'messages':messages,'source_facts':facts,'source_facts_sha256':digest(facts),'oracle_trace':trace,
      'metadata':{'adapter':'lossless-go-carriers-v1','adapter_map':adapter,'wire_roles_preserved':True,'not_ordinary_chat':True,
        'synthetic':True,'expected_calls':len(trace),'expected_stop':'EOS_after_final_assistant','user_has_no_explicit_call_order':True,
        'lookup_tools_available':False,'all_calls_required_only_after_missing_information_resolved':True},'deployment':False}


def build(out,train=3000,dev=300,sealed=300):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);facts_seen=set();counts=Counter();steps=Counter();max_len=Counter();chars=Counter();schema_chars=Counter()
    for split,n in [('train',train),('opened-dev',dev),('sealed',sealed)]:
        with (out/(split+'.jsonl')).open('x',encoding='utf-8',newline='\n') as f:
            cursor=0
            for index in range(n):
                family=FAMILIES[index%len(FAMILIES)]
                while True:
                    r=make_scene(cursor,split,family,primary=split=='train' and index==0);cursor+=1
                    if r['fact_id'] not in facts_seen:break
                facts_seen.add(r['fact_id']);f.write(dumps(r)+'\n');counts[split+':'+family]+=1;steps[split+':'+str(len(r['oracle_trace']))]+=1
                length=100+sum(len(m['content'])+3 for m in r['messages']);max_len[split]=max(max_len[split],length)
                if length>2048:raise ValueError('over context; refuse truncation')
                chars[split]+=sum(len(m['content']) for m in r['wire_messages'] if m['role'] in ('user','assistant'));schema_chars[split]+=len(r['wire_messages'][0]['content'])
    manifest={'schema':'natural-goal-planning-tools-v1','rows':{'train':train,'opened-dev':dev,'sealed':sealed},'family_counts':dict(counts),
      'calls_per_scene':dict(steps),'max_conservative_encoded_length':dict(max_len),'wire_user_assistant_characters_excluding_schema':dict(chars),
      'schema_context_characters':dict(schema_chars),'name_pools':NAMES,'task_tag_occurrences_anywhere':0,'lookup_tools_available':False,
      'primary_example':'20元买3本每本4元的本子；multiply→12，subtract→8，最终还剩8元',
      'split_policy':'disjoint scene/document/semantic fact signatures and names; fact key excludes names and schema variants',
      'source':'user-provided fictional school stationery arithmetic premises; no external fact lookup',
      'limits':['eight controlled natural goal families, not proof of open-ended planning','data correctness is not model capability','no experiment/model training or deployment'],
      'training_ready':False,'deployment':False,'builder_sha256':sha(__file__),'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dumps(manifest));return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path('data/planning-tools-course-v1/goal-planning-v1'));p.add_argument('--train',type=int,default=3000);p.add_argument('--dev',type=int,default=300);p.add_argument('--sealed',type=int,default=300)
    a=p.parse_args();build(a.out,a.train,a.dev,a.sealed)
