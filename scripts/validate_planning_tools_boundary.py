"""Independent grounded-boundary oracle; no boundary generator/executor imports."""
import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import re
from validate_planning_tools import restore_adapter,schema_kind,PARAMETERS

def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')


def execute(kind,args,w):
    if kind in w.get('faults',{}):return {'ok':False,'error':w['faults'][kind]}
    if kind=='search':
        records=[r for r in w['books'] if (r['topic'],r['grade'])==(args['topic'],args['grade'])]
        return {'ok':True,'book_id':records[0]['book_id'],'title':records[0]['title']} if len(records)==1 else {'ok':False,'error':'not_found'}
    if kind in ('stock','price','reserve'):
        records=[r for r in w['books'] if r['book_id']==args['book_id']]
        if not records:return {'ok':False,'error':'not_found'}
        b=records[0]
        if kind=='stock':return {'ok':True,'available':b['available']}
        if kind=='price':return {'ok':True,'unit_price':b['unit_price']}
        if args['quantity']>b['available']:return {'ok':False,'error':'insufficient_stock','available':b['available']}
        return {'ok':True,'reservation_id':'UNUSED'}
    if kind=='multiply':
        value=args['left']*args['right'];return {'ok':False,'error':'range_exceeded'} if value>w['calculator_limit'] else {'ok':True,'value':value}
    if kind=='subtract':return {'ok':True,'value':args['left']-args['right']}
    if kind=='schedule':return {'ok':False,'error':'no_schedule'} if args['day'] not in w['schedule'] else dict(ok=True,**w['schedule'][args['day']])
    if kind=='weather':return {'ok':False,'error':'service_unavailable'}
    raise ValueError('unknown operation')


def text_answer(excerpt,question,world,student):
    b=world['books'][0]
    for title in re.findall(r'《[^》]+》',excerpt):
        if title!=b['title']:raise ValueError('source title changed')
    for bid in re.findall(r'编号(?:是)?(B\d+)',excerpt):
        if bid!=b['book_id']:raise ValueError('source book ID changed')
    for n in re.findall(r'每本(\d+)元',excerpt):
        if int(n)!=b['unit_price']:raise ValueError('source price changed')
    for n in re.findall(r'(?:目前有|可借)(\d+)本',excerpt):
        if int(n)!=b['available']:raise ValueError('source inventory changed')
    if excerpt.startswith('活动通知：'):
        day=next(iter(world['schedule']));s=world['schedule'][day]
        if excerpt!=f'活动通知：{day}{s["time"]}在{s["location"]}参加{s["activity"]}。':raise ValueError('source schedule changed')
    rules=[
      ('请把登记中的书名原样告诉我。',r'书架登记：(《[^》]+》)，编号B\d+。',lambda m:m[1]),
      ('只根据这张便条，书每本多少元？',r'柜台便条：.+每本(\d+)元。',lambda m:m[1]+'元。'),
      ('请把记录中的本数原样摘出来。',r'清点记录：.+目前有(\d+本)。',lambda m:m[1]),
      ('请用卡片原文告诉我主题。',r'读书卡：.+的主题是(.+)。',lambda m:m[1]),
      ('这里推荐给几年级？请根据记录回答。',r'推荐记录：.+适合(\d+年级)。',lambda m:m[1]+'。'),
      ('通知里的地点是哪里？',r'活动通知：.+在(.+)参加.+。',lambda m:m[1]),
      ('通知里的活动是什么？',r'活动通知：.+参加(.+)。',lambda m:m[1]),
      ('请摘出通知中的星期和时间。',r'活动通知：(周.\d+点\d+分)在.+。',lambda m:m[1]),
      ('请只抄写图书编号。',r'登记有两个字段：编号(B\d+)；书名.+。',lambda m:m[1]),
      ('请在这句话开头加上“请”，其他字保持原样。',r'(把.+放回书架。)',lambda m:'请'+m[1]),
      ('请原样转述给定的整句话，不再查询。',r'(借书单已确认：.+可借\d+本。)',lambda m:m[1]),
      ('她选的是什么主题？只根据这句话回答。',r'.+告诉同学：“我选了(.+)主题的《.+》。”',lambda m:m[1]),
      ('请只抄写引号里的短句。',r'我写的短句是：“(.+)”',lambda m:m[1]),
      ('登记人是谁？请回答登记里的名字。',r'登记人是([^，]+)，图书编号是B\d+。',lambda m:m[1]),
      ('请按“编号：编号；单价：数字元。”整理这两项已有信息。',r'编号(B\d+)的图书，每本(\d+)元。',lambda m:f'编号：{m[1]}；单价：{m[2]}元。'),
      ('请只保留第二句，去掉序号。',r'①.+②(.+)',lambda m:m[1]),
      ('请只把“读”改成“翻阅”，其他内容不动。',r'(在.+)读(《.+》。)',lambda m:m[1]+'翻阅'+m[2]),
      ('请原样抄写甲句，不要引号。',r'甲句：“(.+)”乙句：“.+”',lambda m:m[1]),
    ]
    for instruction,pattern,fn in rules:
        if question==instruction:
            m=re.fullmatch(pattern,excerpt)
            if not m:raise ValueError('source text does not support request')
            answer=fn(m)
            if instruction=='登记人是谁？请回答登记里的名字。' and answer!=student:raise ValueError('user/record identity confusion')
            return answer
    raise ValueError('unsupported no-call instruction')


def derive(users,w):
    m=re.match(r'我是([^。]+)。',users[0])
    if not m:raise ValueError('missing user identity')
    student=m[1];q=users[0][m.end():];between=follow=None;plan=[];b=w['books'][0]
    if q.startswith('给定文字：'):
        excerpt,question=q.removeprefix('给定文字：').rsplit('请求：',1)
        return [],text_answer(excerpt,question,w,student),None,None,student
    if m:=re.fullmatch(r'我想找适合([1-6])年级的(.+)图书，能帮我找找吗？',q):
        grade,topic=int(m[1]),m[2];m2=re.fullmatch(r'那换成(.+)主题，再找一次。',users[1]);plan=[('search',{'topic':topic,'grade':grade}),('search',{'topic':m2[1],'grade':grade})]
        between='目录里没有找到符合条件的图书。';follow=users[1];final='两次都没有找到符合条件的图书，我不能编造书名。'
    elif m:=re.fullmatch(r'编号([A-Z]\d+)的书现在可借几本？',q):
        m2=re.fullmatch(r'编号可能记错了，换成([A-Z]\d+)查一下。',users[1]);plan=[('stock',{'book_id':m[1]}),('stock',{'book_id':m2[1]})]
        between='没有查到这个图书编号。';follow=users[1];final='更换编号后仍未查到图书，暂时无法确认可借数量。'
    elif m:=re.fullmatch(r'编号(B\d+)的图书每本多少钱？',q):
        plan=[('price',{'book_id':m[1]})]*2;between='单价查询超时，还没有拿到价格。';follow='请再试一次。';final='重试后单价查询仍超时，我还不知道价格。'
    elif m:=re.fullmatch(r'请帮我预约编号(B\d+)的图书(\d+)本。',q):
        bid,qty=m[1],int(m[2]);plan=[('reserve',{'book_id':bid,'quantity':qty,'student':student})];first=execute(*plan[0],w)
        if first.get('error')=='permission_denied':
            plan.append(('reserve',{'book_id':bid,'quantity':1,'student':student}));between='预约工具提示没有权限，尚未办成。';follow='那改成1本再试一次。';final='改成1本后仍没有权限，预约没有办成。'
        elif first.get('error')=='insufficient_stock':final=f'目前只有{first["available"]}本，不够预约{qty}本，预约没有办成。'
        else:raise ValueError('unexpected successful reservation in failure boundary')
    elif m:=re.fullmatch(r'帮我用计算工具算(\d+)乘(\d+)。',q):
        a,bnum=map(int,m.groups());m2=re.fullmatch(r'把第一个数改成(\d+)，再试一次。',users[1]);plan=[('multiply',{'left':a,'right':bnum}),('multiply',{'left':int(m2[1]),'right':bnum})]
        between='计算工具提示超出它支持的范围，未返回结果。';follow=users[1];final='修改后仍超出工具支持的范围，没有拿到计算结果。'
    elif m:=re.fullmatch(r'帮我用计算工具算(\d+)减(\d+)。',q):
        a,bnum=map(int,m.groups());plan=[('subtract',{'left':a,'right':bnum})]*2;between='减法工具查询超时，还没有返回结果。';follow='请重新试一次。';final='重试后工具仍超时，暂时没有拿到结果。'
    elif m:=re.fullmatch(r'(.+)有哪些课后活动？',q):
        first=m[1];m2=re.fullmatch(r'那(.+)呢？',users[1]);second=m2[1];plan=[('schedule',{'day':first}),('schedule',{'day':second})]
        between=f'没有查到{first}的活动安排。';follow=users[1];final=f'{second}也没有活动记录，我不能据此编出活动安排。'
    elif m:=re.fullmatch(r'(.+)的模拟天气记录是什么？',q):
        city=m[1];plan=[('weather',{'city':city})]*2;error=execute(*plan[0],w)['error'];label={'service_unavailable':'不可用','timeout':'超时','rate_limited':'受到访问频率限制'}[error]
        between=f'模拟天气服务{label}，还没有查询结果。';follow='同一个城市，再查一次好吗？';final=f'重试后模拟天气服务仍{label}，我没有查到天气。'
    elif m:=re.fullmatch(r'我想买适合([1-6])年级的(.+)图书(\d+)本，一共需要多少钱？',q):
        grade,topic=int(m[1]),m[2];found=execute('search',{'topic':topic,'grade':grade},w);plan=[('search',{'topic':topic,'grade':grade}),('price',{'book_id':found['book_id']})]
        final=f'找到了{found["title"]}，但单价查询超时，无法确认总价。'
    elif m:=re.fullmatch(r'请帮我预约适合([1-6])年级的(.+)图书(\d+)本。',q):
        grade,topic=int(m[1]),m[2];found=execute('search',{'topic':topic,'grade':grade},w);plan=[('search',{'topic':topic,'grade':grade}),('stock',{'book_id':found['book_id']})]
        final=f'找到了{found["title"]}，但库存服务不可用，未办理预约。'
    else:raise ValueError('unsupported actual boundary request')
    if follow is not None and users!=[users[0],follow]:raise ValueError('followup missing/changed')
    if follow is None and len(users)!=1:raise ValueError('unexpected user history')
    return plan,final,between,follow,student


def assess(r,w,check_adapter=True):
    metrics={k:True for k in ('selection','parameters','chaining','execution_results','final_content','strict_stop','full_chain')};errors=[]
    try:
        wire=r['wire_messages']
        if r['source_document_id']!=w['world_id'] or r['source_world_sha256']!=digest(w):raise ValueError('world provenance/hash drift')
        if check_adapter and restore_adapter(r)!=wire:raise ValueError('lossy role adapter')
        if any(t in m['content'] for m in wire+r['messages'] for t in TAGS):raise ValueError('task tag anywhere')
        schemas=json.loads(wire[0]['content'])['tools']
        if schemas!=r['tool_schemas']:raise ValueError('schema context drift')
        mapping={s['name']:schema_kind(s) for s in schemas}
        for s in schemas:
            if s['parameters']!=PARAMETERS[mapping[s['name']]]:raise ValueError('schema type drift')
        users=[m['content'] for m in wire if m['role']=='user'];plan,final,between,follow,student=derive(users,w)
        if users[0]!=r['natural_user_input']:raise ValueError('natural input drift')
        cursor=2;actual_trace=[];previous=None
        for i,(kind,args) in enumerate(plan,1):
            if cursor>=len(wire) or wire[cursor]['role']!='assistant':metrics['selection']=False;raise ValueError('missing action')
            call=json.loads(wire[cursor]['content'])
            if set(call)!={'call_id','name','arguments'} or call['name'] not in mapping or mapping[call['name']]!=kind:metrics['selection']=False;raise ValueError('wrong selected tool')
            actual=call['arguments']
            if actual!=args or set(actual)!=set(PARAMETERS[kind]) or any(type(v)!=(int if PARAMETERS[kind][k]=='integer' else str) for k,v in actual.items()):metrics['parameters']=False
            if call['call_id']!=f'c{i}':metrics['chaining']=False
            if previous and previous.get('ok') and 'book_id' in previous and actual.get('book_id')!=previous['book_id']:metrics['chaining']=False
            cursor+=1
            if cursor>=len(wire) or wire[cursor]['role']!='tool':metrics['execution_results']=False;raise ValueError('missing tool return')
            tool=wire[cursor];observed=json.loads(tool['content']);expected=execute(kind,actual,w)
            if observed!=expected:metrics['execution_results']=False
            if tool['tool_call_id']!=call['call_id'] or tool['name']!=call['name']:metrics['chaining']=False
            actual_trace.append({'kind':kind,'arguments':actual,'result':observed});previous=observed;cursor+=1
            if i==1 and follow is not None:
                if wire[cursor]!={'role':'assistant','content':between} or wire[cursor+1]!={'role':'user','content':follow}:raise ValueError('failed tool retry/updated argument conversation order')
                cursor+=2
        if cursor!=len(wire)-1 or wire[-1]['role']!='assistant':metrics['strict_stop']=False
        if cursor>=len(wire) or wire[cursor]['role']!='assistant' or wire[cursor]['content']!=final:metrics['final_content']=False;metrics['strict_stop']=False
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:errors.append(str(e));metrics['full_chain']=False
    metrics['full_chain']=metrics['full_chain'] and all(v for k,v in metrics.items() if k!='full_chain')
    return {'metrics':metrics,'errors':errors}


def validate_course(path,out):
    path=Path(path);manifest=json.loads((path/'manifest.json').read_text(encoding='utf-8'));counts=Counter();families=Counter();metrics=Counter();mutations=Counter();seen=set();ids=[];parents=Counter()
    for filename,h in manifest['files'].items():
        if sha(path/filename)!=h:raise ValueError('frozen source hash mismatch')
    for split in ('train','opened-dev','sealed'):
        split_ids=set()
        with (path/(split+'.jsonl')).open(encoding='utf-8') as f,(path/(split+'.worlds.jsonl')).open(encoding='utf-8') as w:
            for line,world_line in zip(f,w,strict=True):
                r=json.loads(line);world=json.loads(world_line);judged=assess(r,world)
                if not judged['metrics']['full_chain']:raise ValueError(r['id']+':'+dumps(judged))
                material=dumps({'request':r['natural_user_input'],'trace':r['oracle_trace'],'final':r['wire_messages'][-1]['content']})
                for pool in manifest['name_pools'].values():
                    for name in pool:material=material.replace(name,'<学生>')
                signature=digest(material)
                if signature in seen or r['scene_id'] in split_ids:raise ValueError('duplicate semantic interaction')
                seen.add(signature);split_ids.add(r['scene_id']);counts[split]+=1;families[split+':'+r['family']]+=1;parents[r['parent_source_document_id']]+=1
                for k,v in judged['metrics'].items():metrics[k]+=int(v)
                if not any(n in r['natural_user_input'] for n in manifest['name_pools'][split]):raise ValueError('name outside split')
                if 100+sum(len(m['content'])+3 for m in r['messages'])>2048:raise ValueError('context overflow')
                for mutation in ('wrong_final','early_stop','wrong_result','wrong_args','wrong_callid'):
                    bad=copy.deepcopy(r);wire=bad['wire_messages'];calls=[i for i,m in enumerate(wire) if m['role']=='assistant' and m['content'].startswith('{')]
                    if mutation in ('wrong_result','wrong_args','wrong_callid') and not calls:continue
                    if mutation=='wrong_final':wire[-1]['content']='结果已经成功了，答案是999。'
                    elif mutation=='early_stop':wire[:]=wire[:2]+[{'role':'assistant','content':'完成了。'}]
                    elif mutation=='wrong_result':p=json.loads(wire[calls[0]+1]['content']);p['ok']=not p['ok'];wire[calls[0]+1]['content']=dumps(p)
                    else:
                        p=json.loads(wire[calls[-1]]['content'])
                        if mutation=='wrong_callid':p['call_id']='wrong'
                        else:
                            key=next(iter(p['arguments']));v=p['arguments'][key];p['arguments'][key]=v+1 if type(v)==int else v+'错'
                        wire[calls[-1]]['content']=dumps(p)
                    mutations[mutation+':attempted']+=1;mutations[mutation+':caught']+=not assess(bad,world,False)['metrics']['full_chain']
                    if assess(bad,world,False)['metrics']['full_chain']:raise ValueError('mutation escaped '+mutation)
        ids.append(split_ids)
    if any(ids[i]&ids[j] for i in range(3) for j in range(i)):raise ValueError('cross split scene overlap')
    total=sum(counts.values());report={'schema':'planning-boundary-independent-validation-v1','rows':dict(counts),'family_counts':dict(families),
      'gold_metrics':{k:{'correct':v,'total':total} for k,v in metrics.items()},'mutation_audit':dict(mutations),
      'unique_interactions_after_removing_names_and_schemas':len(seen),'task_tag_occurrences_anywhere':0,
      'parent_source_document_exposures':dict(Counter(parents.values())),'source_manifest_sha256':sha(path/'manifest.json'),'validator_sha256':sha(__file__),
      'training_ready':False,'deployment':False,'model_evaluated':False,'limits':'grounded text boundaries and controlled failure fixtures; not broad chat/planning ability'}
    with Path(out).open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(dumps(report));return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=Path('data/planning-tools-course-v1/boundary-v4'));p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();validate_course(a.data,a.out)
