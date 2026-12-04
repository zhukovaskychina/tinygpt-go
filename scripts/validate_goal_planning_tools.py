"""Independent text/schema arithmetic planner oracle. No generator imports."""
import argparse
from collections import Counter,defaultdict
import copy
import hashlib
import json
from pathlib import Path
import re
from validate_planning_tools import restore_adapter


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')


def parse_schema(s):
    m=re.fullmatch(r'(?:计算|返回)([a-z_]+)(乘|减|加)([a-z_]+)(?:，返回整数结果。|的整数结果。)',s['description'])
    if not m:raise ValueError('unknown actual schema semantics')
    left,verb,right=m.groups()
    if s['parameters']!={left:'integer',right:'integer'}:raise ValueError('schema parameters disagree with description')
    return {'乘':'multiply','减':'subtract','加':'add'}[verb],left,right


def parse_goal(users):
    name=re.match(r'我是([^。]+)。',users[0])
    if not name:raise ValueError('missing user identity')
    q=users[0][name.end():];plan=[];preface=[];facts={};family=None
    p=r'我有(\d+)元，买(\d+)(本|张|支|块|盒)每(本|张|支|块|盒)(\d+)元的([^，]+)，还剩多少钱？'
    if m:=re.fullmatch(p,q):
        budget,qty,u,v,price,item=m.groups();budget,qty,price=map(int,(budget,qty,price));family='remaining'
        if u!=v:raise ValueError('inconsistent quantity unit')
        facts=dict(family=family,item=item,unit=u,budget=budget,quantity=qty,unit_price=price);plan=[('multiply',qty,price),('subtract',budget,qty*price)];final=f'还剩{budget-qty*price}元。'
    elif m:=re.fullmatch(r'我想买(\d+)(本|张|支|块|盒)([^，]+)，每(本|张|支|块|盒)(\d+)元，一共要付多少钱？',q):
        qty,u,item,v,price=m.groups();qty,price=int(qty),int(price);family='one_total'
        if u!=v:raise ValueError('inconsistent quantity unit')
        facts=dict(family=family,item=item,unit=u,quantity=qty,unit_price=price);plan=[('multiply',qty,price)];final=f'一共要付{qty*price}元。'
    elif m:=re.fullmatch(r'买(\d+)(本|张|支|块|盒)([^，]+)，每(本|张|支|块|盒)(\d+)元，再买(\d+)本每本(\d+)元的图画册，一共要付多少钱？',q):
        qty,u,item,v,price,qty2,price2=m.groups();qty,price,qty2,price2=map(int,(qty,price,qty2,price2));family='two_totals'
        if u!=v:raise ValueError('inconsistent quantity unit')
        facts=dict(family=family,item=item,unit=u,quantity=qty,unit_price=price,second_quantity=qty2,second_unit_price=price2)
        plan=[('multiply',qty,price),('multiply',qty2,price2),('add',qty*price,qty2*price2)];final=f'一共要付{qty*price+qty2*price2}元。'
    elif m:=re.fullmatch(r'我有(\d+)元，买(\d+)(本|张|支|块|盒)每(本|张|支|块|盒)(\d+)元的([^，]+)，另外花(\d+)元买一个文件袋，还剩多少钱？',q):
        budget,qty,u,v,price,item,extra=m.groups();budget,qty,price,extra=map(int,(budget,qty,price,extra));family='extra_cost'
        if u!=v:raise ValueError('inconsistent quantity unit')
        facts=dict(family=family,item=item,unit=u,budget=budget,quantity=qty,unit_price=price,extra_cost=extra)
        plan=[('multiply',qty,price),('add',qty*price,extra),('subtract',budget,qty*price+extra)];final=f'还剩{budget-qty*price-extra}元。'
    elif m:=re.fullmatch(r'我原有(\d+)元，又收到长辈给的(\d+)元，买文具花了(\d+)元，现在还有多少钱？',q):
        budget,gift,spent=map(int,m.groups());family='gift_remaining';facts=dict(family=family,budget=budget,gift=gift,spent=spent)
        plan=[('add',budget,gift),('subtract',budget+gift,spent)];final=f'现在还有{budget+gift-spent}元。'
    elif m:=re.fullmatch(r'我有(\d+)元，想买(\d+)(本|张|支|块|盒)([^，]+)，买完还剩多少钱？',q):
        budget,qty,u,item=m.groups();budget,qty=int(budget),int(qty);family='missing_price'
        if len(users)!=2 or not (m:=re.fullmatch(r'每'+u+r'(\d+)元。',users[1])):raise ValueError('missing price must be supplied by user')
        price=int(m[1]);preface=[f'每{u}{item}多少元？'];facts=dict(family=family,item=item,unit=u,budget=budget,quantity=qty,unit_price=price)
        plan=[('multiply',qty,price),('subtract',budget,qty*price)];final=f'还剩{budget-qty*price}元。'
    elif m:=re.fullmatch(r'我有(\d+)元，想买(\d+)(本|张|支|块|盒)([^，]+)，听说每(本|张|支|块|盒)(\d+)元，不过等一下，我还要确认单价。',q):
        budget,qty,u,item,v,old=m.groups();budget,qty,old=map(int,(budget,qty,old));family='correct_price'
        if u!=v:raise ValueError('inconsistent quantity unit')
        if len(users)!=2 or not (m:=re.fullmatch(r'刚才的单价说错了，每'+u+r'其实是(\d+)元。买完还剩多少钱？',users[1])):raise ValueError('missing latest price correction')
        price=int(m[1]);preface=['好的，我等你确认单价。'];facts=dict(family=family,item=item,unit=u,budget=budget,quantity=qty,unit_price=price,original_unit_price=old)
        plan=[('multiply',qty,price),('subtract',budget,qty*price)];final=f'还剩{budget-qty*price}元。'
    elif m:=re.fullmatch(r'我有(\d+)元，([^，]+)每(本|张|支|块|盒)(\d+)元，买完还剩多少钱？',q):
        budget,item,u,price=m.groups();budget,price=int(budget),int(price);family='missing_quantity'
        if len(users)!=2 or not (m:=re.fullmatch(r'我想买(\d+)'+u+r'。',users[1])):raise ValueError('missing quantity must be supplied by user')
        qty=int(m[1]);preface=[f'你想买几{u}{item}？'];facts=dict(family=family,item=item,unit=u,budget=budget,quantity=qty,unit_price=price)
        plan=[('multiply',qty,price),('subtract',budget,qty*price)];final=f'还剩{budget-qty*price}元。'
    else:raise ValueError('unsupported natural arithmetic goal')
    if not preface and len(users)!=1:raise ValueError('unexpected user history')
    return {'family':family,'plan':plan,'final':final,'preface':preface,'facts':facts,'student':name[1]}


def assess(row,check_adapter=True):
    metrics={k:True for k in ('selection','parameters','chaining','execution_results','clarification','latest_correction','final_content','strict_stop','full_chain')};errors=[];derived=None
    try:
        wire=row['wire_messages']
        if any(t in m['content'] for m in wire+row['messages'] for t in TAGS):raise ValueError('task tag anywhere')
        if check_adapter and restore_adapter(row)!=wire:raise ValueError('lossy role adapter')
        if [m['role'] for m in wire[:2]]!=['system','user']:raise ValueError('bad wire prefix')
        context=json.loads(wire[0]['content']);schemas=context['tools']
        if schemas!=row['tool_schemas']:raise ValueError('schema context drift')
        mapping={s['name']:parse_schema(s) for s in schemas}
        if len(mapping)!=3 or {v[0] for v in mapping.values()}!={'multiply','subtract','add'}:raise ValueError('unexpected lookup or missing arithmetic tools')
        users=[m['content'] for m in wire if m['role']=='user'];derived=parse_goal(users);plan=list(derived['plan']);cursor=2
        if users[0]!=row['natural_user_input']:raise ValueError('natural input drift')
        for expected in derived['preface']:
            if wire[cursor]!={'role':'assistant','content':expected} or wire[cursor+1]['role']!='user':
                metrics['clarification']=False;metrics['latest_correction']=False;raise ValueError('tool action before missing information/correction resolved')
            cursor+=2
        results=[];observed_final=[];call_count=0
        while cursor<len(wire):
            m=wire[cursor]
            if m['role']!='assistant':raise ValueError('expected assistant action')
            if not m['content'].startswith('{'):
                observed_final.append(m['content'])
                if cursor!=len(wire)-1:metrics['strict_stop']=False
                cursor+=1;continue
            call=json.loads(m['content'])
            if set(call)!={'call_id','name','arguments'} or call['name'] not in mapping:metrics['selection']=False;raise ValueError('undeclared/invalid tool call')
            kind,left,right=mapping[call['name']];args=call['arguments']
            if set(args)!={left,right} or any(type(v)!=int for v in args.values()):metrics['parameters']=False;raise ValueError('argument schema mismatch')
            a,b=args[left],args[right]
            # Independent item purchases may be evaluated in either order; addition and multiplication commute.
            if derived['family']=='two_totals' and call_count==0 and kind=='multiply' and sorted((a,b))==sorted(plan[1][1:]):plan[0],plan[1]=plan[1],plan[0]
            if call_count>=len(plan) or kind!=plan[call_count][0]:metrics['selection']=False
            elif ((a,b)!=tuple(plan[call_count][1:]) if kind=='subtract' else sorted((a,b))!=sorted(plan[call_count][1:])):
                metrics['parameters']=False
                if derived['family']=='correct_price':metrics['latest_correction']=False
            if call['call_id']!=f'c{call_count+1}':metrics['chaining']=False
            if call_count:
                prev=results[-1].get('value')
                if derived['family']=='two_totals' and kind=='add':
                    if sorted((a,b))!=sorted(r['value'] for r in results):metrics['chaining']=False
                elif kind=='subtract':
                    linked=a if derived['family']=='gift_remaining' else b
                    if linked!=prev:metrics['chaining']=False
                elif kind=='add' and prev not in (a,b):metrics['chaining']=False
            value=a*b if kind=='multiply' else a-b if kind=='subtract' else a+b
            expected={'ok':True,'value':value};cursor+=1
            if cursor>=len(wire) or wire[cursor]['role']!='tool':metrics['execution_results']=False;raise ValueError('missing actual execution return')
            tool=wire[cursor]
            if tool['tool_call_id']!=call['call_id'] or tool['name']!=call['name']:metrics['chaining']=False
            result=json.loads(tool['content']);results.append(result)
            if result!=expected:metrics['execution_results']=False
            call_count+=1;cursor+=1
        if call_count!=len(plan):metrics['selection']=False;metrics['strict_stop']=False
        if observed_final!=[derived['final']]:metrics['final_content']=False
        if not wire or wire[-1]['role']!='assistant' or observed_final!=[derived['final']]:metrics['strict_stop']=False
    except (ValueError,KeyError,TypeError,IndexError) as e:errors.append(str(e));metrics['full_chain']=False
    metrics['full_chain']=metrics['full_chain'] and all(v for k,v in metrics.items() if k!='full_chain')
    return {'metrics':metrics,'errors':errors,'derived':derived}


def mutate(row,kind):
    r=copy.deepcopy(row);wire=r['wire_messages'];indices=[i for i,m in enumerate(wire) if m['role']=='assistant' and m['content'].startswith('{')]
    if kind=='wrong_result':
        result=json.loads(wire[indices[0]+1]['content']);result['value']+=1;wire[indices[0]+1]['content']=dumps(result)
    elif kind in ('wrong_args','wrong_chaining'):
        i=indices[-1] if kind=='wrong_chaining' else indices[0];call=json.loads(wire[i]['content']);schema=next(s for s in r['tool_schemas'] if s['name']==call['name']);op,left,right=parse_schema(schema)
        key=right if op=='subtract' else left;call['arguments'][key]+=1;wire[i]['content']=dumps(call)
    elif kind=='early_stop':wire[:]=wire[:indices[0]]+[{'role':'assistant','content':'已经算好了。'}]
    elif kind=='extra_after_final':wire.extend(copy.deepcopy(wire[indices[0]:indices[0]+2]))
    else:raise ValueError(kind)
    return r


def validate_course(path,out):
    path=Path(path);manifest=json.loads((path/'manifest.json').read_text(encoding='utf-8'));counts=Counter();metrics=Counter();mutation=Counter();families=Counter();variants=defaultdict(set);fact_sets=[];scene_sets=[];document_sets=[];max_lengths=Counter();primary=None
    guard=Path('out/course-expansion-20261203/composition-inputs.json');guards=json.loads(guard.read_text(encoding='utf-8'))['forbidden_entities'] if guard.exists() else []
    pattern=re.compile('|'.join(map(re.escape,guards))) if guards else None
    for filename,h in manifest['files'].items():
        if sha(path/filename)!=h:raise ValueError('input file hash mismatch')
    for split in ('train','opened-dev','sealed'):
        facts=set();scenes=set();docs=set()
        for line in (path/(split+'.jsonl')).open(encoding='utf-8'):
            r=json.loads(line);judged=assess(r)
            if not judged['metrics']['full_chain']:raise ValueError(r['id']+':'+dumps(judged))
            derived=judged['derived'];source=r['source_facts']
            # Gift problem never mentions an item/unit: those unused fields must not inflate fact uniqueness.
            clean={k:v for k,v in source.items() if derived['family']!='gift_remaining' or k not in ('item','unit')}
            if clean!=derived['facts'] or r['source_facts_sha256']!=digest(source) or r['fact_id']!='goal-fact-'+digest(source):raise ValueError('text/fact provenance mismatch')
            key=digest(derived['facts'])
            if key in facts or r['scene_id'] in scenes or r['source_document_id'] in docs:raise ValueError('reused semantic facts/scene/document')
            facts.add(key);scenes.add(r['scene_id']);docs.add(r['source_document_id'])
            if r['split']!=split or derived['student'] not in manifest['name_pools'][split]:raise ValueError('split/name mismatch')
            if split=='train' and pattern and pattern.search(''.join(m['content'] for m in r['wire_messages'])):raise ValueError('global heldout name')
            length=100+sum(len(m['content'])+3 for m in r['messages']);max_lengths[split]=max(max_lengths[split],length)
            if length>2048:raise ValueError('context overflow')
            counts[split]+=1;families[split+':'+derived['family']]+=1
            for k,v in judged['metrics'].items():metrics[k]+=int(v)
            for s in r['tool_schemas']:variants[parse_schema(s)[0]].add(tuple(s['parameters']))
            if split=='train' and counts[split]==1:primary={'input':r['natural_user_input'],'trace':r['oracle_trace'],'final':r['wire_messages'][-1]['content']}
            if counts[split]<=200:
                for kind in ('wrong_args','wrong_result','wrong_chaining','early_stop','extra_after_final'):
                    if kind=='wrong_chaining' and len(derived['plan'])<2:continue
                    bad=assess(mutate(r,kind),False);mutation[kind+':attempted']+=1;mutation[kind+':caught']+=not bad['metrics']['full_chain']
                    if bad['metrics']['full_chain']:raise ValueError('mutation escaped '+kind)
        fact_sets.append(facts);scene_sets.append(scenes);document_sets.append(docs)
    for groups in (fact_sets,scene_sets,document_sets,[set(v) for v in manifest['name_pools'].values()]):
        if any(groups[i]&groups[j] for i in range(3) for j in range(i)):raise ValueError('cross-split isolation failure')
    total=sum(counts.values());report={'schema':'goal-planning-independent-oracle-v1','rows':dict(counts),'family_counts':dict(families),
      'gold_metrics':{k:{'correct':v,'total':total,'rate':v/total} for k,v in metrics.items()},'mutation_audit':dict(mutation),
      'parameter_variants':{k:[list(x) for x in sorted(v)] for k,v in variants.items()},'max_conservative_encoded_length':dict(max_lengths),
      'primary_example':primary,'task_tag_occurrences_anywhere':0,'cross_split_scene_fact_document_name_overlap':0,
      'global_holdout_names_checked':len(guards),'global_train_holdout_hits':0,'source_manifest_sha256':sha(path/'manifest.json'),
      'validator_sha256':sha(__file__),'model_evaluated':False,'training_ready':False,'deployment':False,
      'mutation_scope':'first 200 rows per split; chaining only when >=2 operations','limits':'controlled 8-family goal arithmetic; no proof of model/open-ended planning'}
    with Path(out).open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(dumps(report));return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=Path('data/planning-tools-course-v1/goal-planning-v1'));p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();validate_course(a.data,a.out)
