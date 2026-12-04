"""Independent OFFLINE oracle. Does not import generator/planner/executor."""
import argparse
from collections import Counter,defaultdict
import copy
import hashlib
import json
from pathlib import Path
import re


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def schema_kind(schema):
    d=schema['description']
    if ('主题' in d and '年级' in d):return 'search'
    if '可借数量' in d or '库存本数' in d:return 'stock'
    if '单价' in d or '每本需要多少元' in d:return 'price'
    if '相乘' in d or '乘积' in d:return 'multiply'
    if '相减' in d or 'left减去right' in d:return 'subtract'
    if '预约' in d:return 'reserve'
    if '活动' in d and '星期' in d:return 'schedule'
    if '天气' in d:return 'weather'
    raise ValueError('unrecognized schema description')


PARAMETERS={'search':{'topic':'string','grade':'integer'},'stock':{'book_id':'string'},'price':{'book_id':'string'},
 'reserve':{'book_id':'string','quantity':'integer','student':'string'},'multiply':{'left':'integer','right':'integer'},
 'subtract':{'left':'integer','right':'integer'},'schedule':{'day':'string'},'weather':{'city':'string'}}


def derive_request(users,world):
    """No family/expected_trace/answer metadata is used to recover the task."""
    q=users[0];student=None;bid=None;topic=None;grade=None;quantity=None;budget=None;kind=None;preface=[]
    patterns=[('stock',r'请帮(.+)查一下编号(B\d+)的图书目前可借几本。'),
      ('price',r'请帮(.+)查一下编号(B\d+)的图书每本多少元。'),
      ('search',r'请给(.+)找一本适合([1-6])年级的(.+)图书，告诉我书名和编号。'),
      ('schedule',r'请帮(.+)查(周[一二三四五])的课后活动，告诉我活动、地点和时间。'),
      ('search_stock',r'请给(.+)找一本适合([1-6])年级的(.+)图书，再查它目前可借几本。'),
      ('search_price',r'请给(.+)找一本适合([1-6])年级的(.+)图书，再查它每本多少元。'),
      ('reservation',r'请给(.+)找一本适合([1-6])年级的(.+)图书，如果够借，就帮我预约(\d+)本；不够请如实告诉我。'),
      ('total',r'(.+)想买编号(B\d+)的图书(\d+)本，请先查单价，再计算总价。'),
      ('change',r'(.+)想买编号(B\d+)的图书(\d+)本，请先查单价，再计算总价。我付(\d+)元，请再算应找回多少元。'),
      ('clarify',r'(.+)想买编号(B\d+)的图书，请先问清数量，再查单价并计算总价。'),
      ('correct',r'(.+)想买编号(B\d+)的图书(\d+)本，不过先别查也别算，等我确认数量。'),
      ('failure',r'请帮(.+)查询(.+)的模拟天气记录，服务失败就直接告诉我，别猜天气。'),
      ('no_tool',r'(.+)今天把借来的书按时还了，请用一句话鼓励我，不用查询。')]
    match=None
    for candidate,pattern in patterns:
        if match:=re.fullmatch(pattern,q):kind=candidate;break
    if not match:raise ValueError('unrecognized actual natural request')
    values=list(match.groups());student=values[0]
    if kind in ('stock','price','total','change','clarify','correct'):bid=values[1]
    if kind in ('search','search_stock','search_price','reservation'):
        grade=int(values[1]);topic=values[2]
        books=[b for b in world['books'] if b['topic']==topic and b['grade']==grade]
        if len(books)!=1:raise ValueError('search fixture is not unique')
        bid=books[0]['book_id']
    if kind in ('total','change'):quantity=int(values[2])
    if kind=='change':budget=int(values[3])
    if kind=='reservation':quantity=int(values[3])
    if kind in ('clarify','correct'):
        if len(users)!=2:raise ValueError('missing quantity followup')
        pattern=r'我想买(\d+)本。' if kind=='clarify' else r'改成(\d+)本，请查单价并计算总价。'
        m=re.fullmatch(pattern,users[1])
        if not m:raise ValueError('bad quantity followup')
        quantity=int(m[1]);preface=['你想买几本？'] if kind=='clarify' else ['好的，我先等你确认数量。']
    elif len(users)!=1:raise ValueError('unexpected user content')
    book=next((b for b in world['books'] if b['book_id']==bid),None)
    plan=[]
    if kind in ('search','search_stock','search_price','reservation'):plan.append(('search',{'topic':topic,'grade':grade}))
    if kind in ('stock','search_stock','reservation'):plan.append(('stock',{'book_id':bid}))
    if kind in ('price','search_price','total','change','clarify','correct'):plan.append(('price',{'book_id':bid}))
    if kind in ('total','change','clarify','correct'):
        plan.append(('multiply',{'left':book['unit_price'],'right':quantity}))
    if kind=='change':plan.append(('subtract',{'left':budget,'right':book['unit_price']*quantity}))
    if kind=='reservation' and book['available']>=quantity:plan.append(('reserve',{'book_id':bid,'quantity':quantity,'student':student}))
    if kind=='schedule':plan.append(('schedule',{'day':values[1]}))
    if kind=='failure':plan.append(('weather',{'city':values[1]}))
    if kind in ('stock','search_stock'):final=f'这本图书目前可借{book["available"]}本。'
    elif kind in ('price','search_price'):final=f'这本图书每本{book["unit_price"]}元。'
    elif kind=='search':final=f'找到{book["title"]}，编号是{book["book_id"]}。'
    elif kind=='schedule':
        day=values[1];s=world['schedule'][day];final=f'{day}的课后活动是{s["activity"]}，地点在{s["location"]}，时间是{s["time"]}。'
    elif kind in ('total','clarify','correct'):final=f'{quantity}本图书一共{book["unit_price"]*quantity}元。'
    elif kind=='change':final=f'图书总价{book["unit_price"]*quantity}元，应找回{budget-book["unit_price"]*quantity}元。'
    elif kind=='reservation':
        if book['available']<quantity:final=f'这本图书目前只有{book["available"]}本，不够预约{quantity}本，未办理预约。'
        else:final=f'已为{student}预约{quantity}本图书，预约编号是R{world["world_id"].split("-")[-1]}。'
    elif kind=='failure':final='模拟天气服务暂时不可用，我没有查到天气，不能猜测。'
    else:final='你按时归还图书，认真守约，做得很好。'
    return plan,final,preface,student


def independent_execute(kind,args,world):
    if kind=='search':
        records=[b for b in world['books'] if (b['topic'],b['grade'])==(args['topic'],args['grade'])]
        if len(records)!=1:return {'ok':False,'error':'not_found'}
        return {'ok':True,'book_id':records[0]['book_id'],'title':records[0]['title']}
    if kind in ('stock','price','reserve'):
        records=[b for b in world['books'] if b['book_id']==args['book_id']]
        if not records:return {'ok':False,'error':'not_found'}
        b=records[0]
        if kind=='stock':return {'ok':True,'available':b['available']}
        if kind=='price':return {'ok':True,'unit_price':b['unit_price']}
        if args['quantity']<1 or args['quantity']>b['available']:return {'ok':False,'error':'insufficient_stock'}
        return {'ok':True,'reservation_id':'R'+world['world_id'].rsplit('-',1)[1],'quantity':args['quantity']}
    if kind=='multiply':return {'ok':True,'value':args['left']*args['right']}
    if kind=='subtract':return {'ok':True,'value':args['left']-args['right']}
    if kind=='schedule':return {'ok':True,**world['schedule'][args['day']]}
    if kind=='weather':
        record=world['weather'].get(args['city'])
        if record is None:return {'ok':False,'error':'not_found'}
        if not record['available']:return {'ok':False,'error':'service_unavailable'}
        return {'ok':True,'weather':record['weather']}
    raise ValueError('unknown operation')


def restore_adapter(row):
    ms=row['messages'];mapping=row['metadata']['adapter_map'];wire=[]
    if len(ms)!=len(mapping) or not ms or len(ms)%2:raise ValueError('invalid adapter length')
    for i,(m,meta) in enumerate(zip(ms,mapping)):
        if m['role']!=('user' if i%2==0 else 'assistant'):raise ValueError('Go roles not alternating')
        if not m['content'] or any(c in m['content'] for c in '\r\n'):raise ValueError('multiline/empty Go message')
        if meta['carrier']=='schema-user-v1':
            if i!=0 or meta['wire_indices']!=[0,1]:raise ValueError('misplaced schema carrier')
            p=json.loads(m['content']);wire.extend([{'role':'system','content':p['schema_context']},{'role':'user','content':p['user_message']}])
            if meta['wire_role']!='system+user':raise ValueError('schema carrier role loss')
        elif meta['carrier']=='tool-result-v1':
            if meta['wire_indices']!=[len(wire)]:raise ValueError('wrong tool wire index')
            p=json.loads(m['content']);wire.append({'role':'tool','name':p['name'],'tool_call_id':p['tool_call_id'],'content':p['tool_result']})
            if meta['wire_role']!='tool' or m['role']!='user':raise ValueError('tool carrier role loss')
        elif meta['carrier']=='identity':
            if meta['wire_indices']!=[len(wire)] or meta['wire_role']!=m['role']:raise ValueError('wrong identity role/index')
            wire.append(dict(m))
        else:raise ValueError('unknown carrier')
    return wire


def assess(row,world,check_adapter=True):
    metrics={k:True for k in ('selection','parameters','chaining','execution_results','final_content','strict_stop','full_chain')}
    errors=[]
    try:
        if row['source_document_id']!=world['world_id'] or row['source_world_sha256']!=digest(world):raise ValueError('source fixture/hash mismatch')
        wire=row['wire_messages']
        if check_adapter and restore_adapter(row)!=wire:raise ValueError('adapter is not lossless')
        if [m['role'] for m in wire[:2]]!=['system','user']:raise ValueError('wire prefix')
        context=json.loads(wire[0]['content']);schemas=context['tools']
        if schemas!=row['tool_schemas']:raise ValueError('wire schema not provided correctly')
        schema_map={};operations=set()
        for schema in schemas:
            kind=schema_kind(schema)
            if schema['parameters']!=PARAMETERS[kind] or kind in operations or schema['name'] in schema_map:raise ValueError('invalid/duplicate schema')
            schema_map[schema['name']]=(kind,schema['parameters']);operations.add(kind)
        users=[m['content'] for m in wire if m['role']=='user']
        if users[0]!=row['natural_user_input'] or any(q.startswith('【') for q in users):raise ValueError('user text mismatch/task tag')
        plan,final,preface,_=derive_request(users,world)
        assistant_noncall=[];calls=[];results=[];cursor=2
        for expected_reply in preface:
            if wire[cursor]!={'role':'assistant','content':expected_reply} or wire[cursor+1]['role']!='user':raise ValueError('clarification/correction order')
            cursor+=2
        while cursor<len(wire):
            item=wire[cursor]
            if item['role']!='assistant':raise ValueError('expected assistant action')
            try:call=json.loads(item['content'])
            except (ValueError,TypeError):
                assistant_noncall.append(item['content'])
                if cursor!=len(wire)-1:metrics['strict_stop']=False
                cursor+=1;continue
            if not isinstance(call,dict) or set(call)!={'call_id','name','arguments'}:raise ValueError('bad call protocol')
            call_no=len(calls);calls.append(call)
            if call['call_id']!=f'c{call_no+1}':metrics['chaining']=False
            if call['name'] not in schema_map:metrics['selection']=False;raise ValueError('undeclared tool')
            actual_kind,params=schema_map[call['name']]
            if call_no>=len(plan) or actual_kind!=plan[call_no][0]:metrics['selection']=False
            args=call['arguments']
            if not isinstance(args,dict) or set(args)!=set(params) or any(type(args[k])!=(int if t=='integer' else str) for k,t in params.items()):metrics['parameters']=False;raise ValueError('schema argument type/keys')
            if call_no>=len(plan) or args!=plan[call_no][1]:metrics['parameters']=False
            # Verify that later actions consume the actual prior result, not a memorized fixture field.
            if results:
                prev=results[-1]
                if not prev.get('ok'):metrics['chaining']=False
                if actual_kind in ('stock','price') and calls[-2]['name'] in schema_map and schema_map[calls[-2]['name']][0]=='search' and args.get('book_id')!=prev.get('book_id'):metrics['chaining']=False
                if actual_kind=='multiply' and args.get('left')!=prev.get('unit_price'):metrics['chaining']=False
                if actual_kind=='subtract' and args.get('right')!=prev.get('value'):metrics['chaining']=False
                if actual_kind=='reserve':
                    if not prev.get('ok') or prev.get('available',-1)<args.get('quantity',0) or args.get('book_id')!=results[0].get('book_id'):metrics['chaining']=False
            expected_result=independent_execute(actual_kind,args,world)
            cursor+=1
            if cursor>=len(wire) or wire[cursor]['role']!='tool':metrics['execution_results']=False;raise ValueError('call has no actual tool return')
            tool=wire[cursor]
            if tool.get('tool_call_id')!=call['call_id'] or tool.get('name')!=call['name']:metrics['chaining']=False
            observed=json.loads(tool['content']);results.append(observed)
            if observed!=expected_result:metrics['execution_results']=False
            cursor+=1
        if len(calls)!=len(plan):metrics['selection']=False;metrics['strict_stop']=False
        if assistant_noncall!=[final]:metrics['final_content']=False
        if not wire or wire[-1]['role']!='assistant' or len(assistant_noncall)!=1 or assistant_noncall[-1]!=final:metrics['strict_stop']=False
    except (ValueError,KeyError,IndexError,TypeError) as e:
        errors.append(str(e));metrics['full_chain']=False
    metrics['full_chain']=metrics['full_chain'] and all(v for k,v in metrics.items() if k!='full_chain')
    return {'metrics':metrics,'errors':errors}


def mutate(row,kind):
    r=copy.deepcopy(row);wire=r['wire_messages'];call_indices=[]
    for i,m in enumerate(wire):
        if m['role']=='assistant':
            try:
                if isinstance(json.loads(m['content']),dict):call_indices.append(i)
            except ValueError:pass
    if not call_indices:return None
    if kind=='wrong_chaining' and len(call_indices)<2:return None
    if kind in ('wrong_args','wrong_chaining'):
        index=call_indices[-1] if kind=='wrong_chaining' else call_indices[0];call=json.loads(wire[index]['content'])
        keys=call['arguments'];key=next(iter(keys))
        if kind=='wrong_chaining':
            if 'book_id' in keys:key='book_id'
            elif 'left' in keys:key='right' if len(call_indices)==3 else 'left'
        v=call['arguments'][key];call['arguments'][key]=v+1 if type(v)==int else v+'错';wire[index]['content']=dumps(call)
    elif kind=='wrong_result':
        index=call_indices[0]+1;result=json.loads(wire[index]['content']);result['ok']=not result['ok'];wire[index]['content']=dumps(result)
    elif kind=='early_stop':wire[:]=wire[:call_indices[0]]+[{'role':'assistant','content':'我已经完成了。'}]
    elif kind=='extra_after_final':wire.extend(copy.deepcopy(wire[call_indices[0]:call_indices[0]+2]))
    else:raise ValueError(kind)
    return r


def validate_course(path,out):
    path=Path(path);manifest=json.loads((path/'manifest.json').read_text(encoding='utf-8'));counts=Counter();sums=Counter();mutations=Counter();names=[];scene_sets=[];fact_sets=[];document_sets=[];schema_order=set();semantic_signatures=set();family_counts=Counter();calls_by_split=Counter();max_lengths=Counter();schema_names=defaultdict(set)
    guard_path=Path('out/course-expansion-20261203/composition-inputs.json')
    guards=json.loads(guard_path.read_text(encoding='utf-8-sig'))['forbidden_entities'] if guard_path.exists() else []
    guard_pattern=re.compile('|'.join(map(re.escape,guards))) if guards else None
    for name,h in manifest['files'].items():
        if sha(path/name)!=h:raise ValueError('frozen file hash mismatch: '+name)
    for split in ('train','opened-dev','sealed'):
        seen_scenes=set();seen_facts=set();seen_docs=set();people=set(manifest['name_pools'][split]);names.append(people)
        with (path/(split+'.jsonl')).open(encoding='utf-8') as f,(path/(split+'.worlds.jsonl')).open(encoding='utf-8') as w:
            for line,world_line in zip(f,w,strict=True):
                r=json.loads(line);world=json.loads(world_line);result=assess(r,world)
                if not result['metrics']['full_chain']:raise ValueError(r['id']+':'+dumps(result))
                wire=r['wire_messages'];actual_trace=[]
                schema_map={s['name']:schema_kind(s) for s in r['tool_schemas']}
                for k,m in enumerate(wire):
                    if m['role']=='assistant' and m['content'].startswith('{'):
                        call=json.loads(m['content']);actual_trace.append({'kind':schema_map[call['name']],'arguments':call['arguments'],'result':json.loads(wire[k+1]['content'])})
                if actual_trace!=r['oracle_trace']:raise ValueError('recorded execution trace drift')
                signature=digest({'request':r['natural_user_input'],'trace':actual_trace,'final':wire[-1]['content']})
                if signature in semantic_signatures:raise ValueError('semantic interaction repeated; schema permutation is not new data')
                semantic_signatures.add(signature)
                if r['split']!=split or r['scene_id'] in seen_scenes or r['fact_id'] in seen_facts or r['source_document_id'] in seen_docs:raise ValueError('split/repeated scene/fact/document')
                if r['fact_id']!='planning-fact-'+digest(world):raise ValueError('fact_id not tied to real world')
                seen_scenes.add(r['scene_id']);seen_facts.add(r['fact_id']);seen_docs.add(r['source_document_id'])
                if not any(n in r['natural_user_input'] for n in people):raise ValueError('name outside split')
                other_names=set().union(*(set(v) for k,v in manifest['name_pools'].items() if k!=split))
                if any(n in ''.join(m['content'] for m in r['wire_messages']) for n in other_names):raise ValueError('foreign split name')
                if split=='train' and guard_pattern and guard_pattern.search(''.join(m['content'] for m in wire)):raise ValueError('global frozen holdout name leaked')
                n=100+sum(len(m['content'])+3 for m in r['messages'])
                if n>2048:raise ValueError('context overflow; never truncate')
                counts[split]+=1
                family_counts[split+':'+r['family']]+=1;calls_by_split[split+':'+str(len(actual_trace))]+=1;max_lengths[split]=max(max_lengths[split],n)
                for k,v in result['metrics'].items():sums[k]+=int(v)
                schema_order.add(tuple(s['name'] for s in r['tool_schemas']))
                for s in r['tool_schemas']:schema_names[schema_kind(s)].add(s['name'])
                # Mutate every family in every split, first 200 rows each (controlled evaluation, no training).
                if counts[split]<=200:
                    for kind in ('wrong_args','wrong_result','wrong_chaining','early_stop','extra_after_final'):
                        bad=mutate(r,kind)
                        if bad is None:continue
                        judged=assess(bad,world,check_adapter=False)
                        mutations[kind+':attempted']+=1;mutations[kind+':caught']+=not judged['metrics']['full_chain']
                        if judged['metrics']['full_chain']:raise ValueError('mutation escaped: '+kind)
        scene_sets.append(seen_scenes);fact_sets.append(seen_facts);document_sets.append(seen_docs)
        if counts[split]!=manifest['rows'][split]:raise ValueError('manifest row count mismatch')
    for sets in (names,scene_sets,fact_sets,document_sets):
        if any(sets[i]&sets[j] for i in range(3) for j in range(i)):raise ValueError('cross-split overlap')
    total=sum(counts.values());report={'schema':'planning-tools-independent-validation-v1','rows':dict(counts),
       'gold_oracle_metrics':{k:{'correct':v,'total':total,'rate':v/total} for k,v in sums.items()},'mutation_audit':dict(mutations),
       'distinct_schema_name_orders':len(schema_order),'source_manifest_sha256':sha(path/'manifest.json'),'validator_sha256':sha(__file__),
       'schema_names_by_operation':{k:sorted(v) for k,v in schema_names.items()},'unique_semantic_interactions':len(semantic_signatures),
       'family_counts':dict(family_counts),'calls_per_scene':dict(calls_by_split),'max_conservative_encoded_length':dict(max_lengths),
       'global_training_holdout_names_checked':len(guards),'global_training_holdout_name_hits':0,
       'mutation_scope':'first 200 rows of each split; wrong_chaining requires >=2 calls; no-call rows inapplicable',
       'split_scene_fact_document_and_name_overlap':0,'model_evaluated':False,'deployment':False,'training_ready':False,
       'limits':['oracle validates this controlled grammar and fixtures, not broad open-world planning','model selection/parameters/chaining/final/stop metrics remain unrun','root final 4% tool curriculum exposure and integration gates still required']}
    with Path(out).open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(dumps(report));return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=Path('data/planning-tools-course-v1'));p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();validate_course(a.data,a.out)
