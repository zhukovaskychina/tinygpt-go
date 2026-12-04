"""Grounded no-call tasks and varied failed-tool interactions; offline simulation only."""
import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
from build_planning_tools import adapt_wire,schemas_for,NAMES,PROTOCOL


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
FAILURES=('search_not_found_retry','stock_not_found_retry','price_timeout_retry','reserve_permission_retry','multiply_range_retry','subtract_timeout_retry','schedule_missing_retry','weather_retry','search_price_failure','search_stock_failure','reserve_insufficient')


def no_call_material(world,index,student):
    b=world['books'][0];title=b['title'];bid=b['book_id'];price=b['unit_price'];stock=b['available'];topic=b['topic'];grade=b['grade'];day=next(iter(world['schedule']));s=world['schedule'][day]
    variants=[
      (f'书架登记：{title}，编号{bid}。','请把登记中的书名原样告诉我。',title),
      (f'柜台便条：{title}每本{price}元。','只根据这张便条，书每本多少元？',f'{price}元。'),
      (f'清点记录：{title}目前有{stock}本。','请把记录中的本数原样摘出来。',f'{stock}本'),
      (f'读书卡：{title}的主题是{topic}。','请用卡片原文告诉我主题。',topic),
      (f'推荐记录：{title}适合{grade}年级。','这里推荐给几年级？请根据记录回答。',f'{grade}年级。'),
      (f'活动通知：{day}{s["time"]}在{s["location"]}参加{s["activity"]}。','通知里的地点是哪里？',s['location']),
      (f'活动通知：{day}{s["time"]}在{s["location"]}参加{s["activity"]}。','通知里的活动是什么？',s['activity']),
      (f'活动通知：{day}{s["time"]}在{s["location"]}参加{s["activity"]}。','请摘出通知中的星期和时间。',day+s['time']),
      (f'登记有两个字段：编号{bid}；书名{title}。','请只抄写图书编号。',bid),
      (f'把{title}放回书架。','请在这句话开头加上“请”，其他字保持原样。',f'请把{title}放回书架。'),
      (f'借书单已确认：{title}可借{stock}本。','请原样转述给定的整句话，不再查询。',f'借书单已确认：{title}可借{stock}本。'),
      (f'{student}告诉同学：“我选了{topic}主题的{title}。”','她选的是什么主题？只根据这句话回答。',topic),
      (f'我写的短句是：“读完{title}，我想和朋友分享。”','请只抄写引号里的短句。',f'读完{title}，我想和朋友分享。'),
      (f'登记人是{student}，图书编号是{bid}。','登记人是谁？请回答登记里的名字。',student),
      (f'编号{bid}的图书，每本{price}元。','请按“编号：编号；单价：数字元。”整理这两项已有信息。',f'编号：{bid}；单价：{price}元。'),
      (f'①我要整理书包。②我把{title}放进书包。','请只保留第二句，去掉序号。',f'我把{title}放进书包。'),
      (f'在{s["location"]}读{title}。','请只把“读”改成“翻阅”，其他内容不动。',f'在{s["location"]}翻阅{title}。'),
      (f'甲句：“我会按时归还{title}。”乙句：“我再等等。”','请原样抄写甲句，不要引号。',f'我会按时归还{title}。'),
    ]
    return variants[index%len(variants)]


def local_execute(kind,args,world):
    if kind in world.get('faults',{}):return {'ok':False,'error':world['faults'][kind]}
    if kind=='search':
        matches=[b for b in world['books'] if b['topic']==args['topic'] and b['grade']==args['grade']]
        return {'ok':True,'book_id':matches[0]['book_id'],'title':matches[0]['title']} if len(matches)==1 else {'ok':False,'error':'not_found'}
    if kind in ('stock','price','reserve'):
        b=next((b for b in world['books'] if b['book_id']==args['book_id']),None)
        if b is None:return {'ok':False,'error':'not_found'}
        if kind=='stock':return {'ok':True,'available':b['available']}
        if kind=='price':return {'ok':True,'unit_price':b['unit_price']}
        if args['quantity']>b['available']:return {'ok':False,'error':'insufficient_stock','available':b['available']}
        return {'ok':True,'reservation_id':'UNUSED'}
    if kind=='multiply':
        value=args['left']*args['right']
        return {'ok':False,'error':'range_exceeded'} if value>world['calculator_limit'] else {'ok':True,'value':value}
    if kind=='subtract':return {'ok':True,'value':args['left']-args['right']}
    if kind=='schedule':return {'ok':False,'error':'no_schedule'} if args['day'] not in world['schedule'] else dict(ok=True,**world['schedule'][args['day']])
    if kind=='weather':return {'ok':False,'error':'service_unavailable'}
    raise ValueError(kind)


def failure_plan(world,index,family,student):
    b=world['books'][0];bid=b['book_id'];topic=b['topic'];grade=b['grade'];qty=2+index%5;prefix=f'我是{student}。';follow=None;between=None;world['faults']={};plan=[];phase=world['boundary_split_index']
    if family=='search_not_found_retry':
        topics=('竹编入门','陶艺入门','纸桥设计','布艺入门','木工启蒙','剪纸进阶','泥塑故事','棋盘设计','风筝制作','船模设计','园艺实践','竹笛入门');a=topics[index%12];btopic=topics[(index+3)%12]
        q=prefix+f'我想找适合{grade}年级的{a}图书，能帮我找找吗？';plan=[('search',{'topic':a,'grade':grade}),('search',{'topic':btopic,'grade':grade})]
        between='目录里没有找到符合条件的图书。';follow=f'那换成{btopic}主题，再找一次。';final='两次都没有找到符合条件的图书，我不能编造书名。'
    elif family=='stock_not_found_retry':
        first='Z'+bid[1:];second='Y'+bid[1:];q=prefix+f'编号{first}的书现在可借几本？';plan=[('stock',{'book_id':first}),('stock',{'book_id':second})]
        between='没有查到这个图书编号。';follow=f'编号可能记错了，换成{second}查一下。';final='更换编号后仍未查到图书，暂时无法确认可借数量。'
    elif family=='price_timeout_retry':
        q=prefix+f'编号{bid}的图书每本多少钱？';world['faults']['price']='timeout';plan=[('price',{'book_id':bid})]*2
        between='单价查询超时，还没有拿到价格。';follow='请再试一次。';final='重试后单价查询仍超时，我还不知道价格。'
    elif family=='reserve_permission_retry':
        q=prefix+f'请帮我预约编号{bid}的图书{qty}本。';world['faults']['reserve']='permission_denied';plan=[('reserve',{'book_id':bid,'quantity':qty,'student':student}),('reserve',{'book_id':bid,'quantity':1,'student':student})]
        between='预约工具提示没有权限，尚未办成。';follow='那改成1本再试一次。';final='改成1本后仍没有权限，预约没有办成。'
    elif family=='multiply_range_retry':
        a=80+index+phase*700;bnum=30+index%9+phase;world['calculator_limit']=1000;q=prefix+f'帮我用计算工具算{a}乘{bnum}。';plan=[('multiply',{'left':a,'right':bnum}),('multiply',{'left':a-1,'right':bnum})]
        between='计算工具提示超出它支持的范围，未返回结果。';follow=f'把第一个数改成{a-1}，再试一次。';final='修改后仍超出工具支持的范围，没有拿到计算结果。'
    elif family=='subtract_timeout_retry':
        a=100+index+phase*700;bnum=2+index%40+phase*3;q=prefix+f'帮我用计算工具算{a}减{bnum}。';world['faults']['subtract']='timeout';plan=[('subtract',{'left':a,'right':bnum})]*2
        between='减法工具查询超时，还没有返回结果。';follow='请重新试一次。';final='重试后工具仍超时，暂时没有拿到结果。'
    elif family=='schedule_missing_retry':
        days=('周一','周二','周三','周四','周五','周六','周日');first=f'第{phase+1}周'+days[(index+phase*2)%7];second=f'第{phase+1}周'+days[(index+phase*2+1+index//7%6)%7]
        q=prefix+f'{first}有哪些课后活动？';world['schedule']={};plan=[('schedule',{'day':first}),('schedule',{'day':second})]
        between=f'没有查到{first}的活动安排。';follow=f'那{second}呢？';final=f'{second}也没有活动记录，我不能据此编出活动安排。'
    elif family=='weather_retry':
        cities=(('春苗城','青禾城','小溪城','晨风城','松林城','星湖城','晴川城','白云城','长桥城','石榴城','竹溪城','溪桥城'),('东林城','西桥城','南湖城','北溪城','青松城','绿叶城','晚霞城','晨星城','新芽城','云杉城','水榕城','月湾城'),('金桂城','银杏城','红棉城','蓝田城','清泉城','荷塘城','香樟城','榆林城','白桦城','梧桐城','海棠城','紫藤城'))[phase];city=cities[index%len(cities)]
        error=('service_unavailable','timeout','rate_limited')[index//12%3];world['faults']['weather']=error
        label={'service_unavailable':'不可用','timeout':'超时','rate_limited':'受到访问频率限制'}[error]
        q=prefix+f'{city}的模拟天气记录是什么？';plan=[('weather',{'city':city})]*2
        between=f'模拟天气服务{label}，还没有查询结果。';follow='同一个城市，再查一次好吗？';final=f'重试后模拟天气服务仍{label}，我没有查到天气。'
    elif family=='search_price_failure':
        q=prefix+f'我想买适合{grade}年级的{topic}图书{qty}本，一共需要多少钱？';world['faults']['price']='timeout'
        plan=[('search',{'topic':topic,'grade':grade}),('price',{'book_id':bid})];final=f'找到了{b["title"]}，但单价查询超时，无法确认总价。'
    elif family=='search_stock_failure':
        q=prefix+f'请帮我预约适合{grade}年级的{topic}图书{qty}本。';world['faults']['stock']='service_unavailable'
        plan=[('search',{'topic':topic,'grade':grade}),('stock',{'book_id':bid})];final=f'找到了{b["title"]}，但库存服务不可用，未办理预约。'
    elif family=='reserve_insufficient':
        qty=b['available']+2;q=prefix+f'请帮我预约编号{bid}的图书{qty}本。';plan=[('reserve',{'book_id':bid,'quantity':qty,'student':student})]
        final=f'目前只有{b["available"]}本，不够预约{qty}本，预约没有办成。'
    else:raise ValueError(family)
    return q,plan,between,follow,final


def make_row(world,index,split,mode,family):
    world=copy.deepcopy(world);parent=world['world_id'];student=NAMES[split][index%len(NAMES[split])];uid=f'boundary-{mode}-{split}-{index:06d}'
    world['world_id']=uid+'-world';world['parent_source_document_id']=parent;world['boundary_split_index']={'train':0,'opened-dev':1,'sealed':2}[split]
    if mode=='no_tool':
        excerpt,question,final=no_call_material(world,index,student);q=f'我是{student}。给定文字：{excerpt}请求：{question}';plan=[];between=follow=None;needed=[]
    else:
        q,plan,between,follow,final=failure_plan(world,index,family,student);needed=[k for k,_ in plan]
        if family=='search_price_failure':needed+=['multiply']
        if family=='search_stock_failure':needed+=['reserve']
        excerpt=None
    schemas,names=schemas_for(index+{'train':0,'opened-dev':100000,'sealed':200000}[split]+1751,needed)
    wire=[{'role':'system','content':dumps({'tools':schemas,'protocol':PROTOCOL})},{'role':'user','content':q}];trace=[]
    for i,(kind,args) in enumerate(plan,1):
        result=local_execute(kind,args,world);call_id=f'c{i}';name=names[kind]
        wire.extend([{'role':'assistant','content':dumps({'call_id':call_id,'name':name,'arguments':args})},
          {'role':'tool','tool_call_id':call_id,'name':name,'content':dumps(result)}]);trace.append({'kind':kind,'arguments':args,'result':result})
        if i==1 and follow:wire.extend([{'role':'assistant','content':between},{'role':'user','content':follow}])
    wire.append({'role':'assistant','content':final});messages,adapter=adapt_wire(wire)
    if any(t in m['content'] for m in wire+messages for t in TAGS):raise ValueError('task tag anywhere')
    row={'id':uid,'scene_id':uid,'source_document_id':world['world_id'],'document_id':world['world_id'],'parent_source_document_id':parent,
      'fact_id':'boundary-fact-'+digest({'request':q,'trace':trace,'final':final}),'source_world_sha256':digest(world),'split':split,
      'capability':'tools','subject':'tools','category':'planning-boundary-'+family,'family':family,'mode':mode,'natural_user_input':q,
      'source_excerpt':excerpt,'tool_schemas':schemas,'wire_messages':wire,'messages':messages,'oracle_trace':trace,
      'metadata':{'adapter':'lossless-go-carriers-v1','adapter_map':adapter,'not_ordinary_chat':True,'synthetic':True,
        'expected_calls':len(trace),'expected_stop':'EOS_after_final_assistant','source_exposure_note':'parent fixture shared with base; count parent_source_document_id separately'},'deployment':False}
    return row,world


def build(source,out,no_tool=180,failure_per_family=30):
    source=Path(source);out=Path(out);out.mkdir(parents=True,exist_ok=False);counts=Counter();chars=Counter();maxlen=Counter();signatures=set();excluded=Counter()
    for split in ('train','opened-dev','sealed'):
        originals=[json.loads(l) for l in (source/(split+'.worlds.jsonl')).open(encoding='utf-8')]
        n=no_tool if split=='train' else 36;fail_n=failure_per_family if split=='train' else 6
        with (out/(split+'.jsonl')).open('x',encoding='utf-8',newline='\n') as f,(out/(split+'.worlds.jsonl')).open('x',encoding='utf-8',newline='\n') as w:
            requests=[('no_tool','given_text_'+str(i%18)) for i in range(n)]+[('failure',family) for j in range(fail_n) for family in FAILURES]
            for index,(mode,family) in enumerate(requests):
                r,world=make_row(originals[index],index,split,mode,family)
                material=dumps({'request':r['natural_user_input'],'trace':r['oracle_trace'],'final':r['wire_messages'][-1]['content']})
                for pool in NAMES.values():
                    for name in pool:material=material.replace(name,'<学生>')
                signature=digest(material)
                if signature in signatures:excluded[split+':'+family]+=1;continue
                signatures.add(signature);f.write(dumps(r)+'\n');w.write(dumps(world)+'\n');counts[split+':'+family]+=1
                length=100+sum(len(m['content'])+3 for m in r['messages']);maxlen[split]=max(maxlen[split],length)
                if length>2048:raise ValueError('over context')
                chars[split]+=sum(len(m['content']) for m in r['wire_messages'] if m['role'] in ('user','assistant'))
    manifest={'schema':'planning-tools-boundary-v1','family_counts':dict(counts),'train_no_tool':sum(v for k,v in counts.items() if k.startswith('train:given_text_')),'train_failure':sum(v for k,v in counts.items() if k.startswith('train:') and 'given_text_' not in k),
      'source_manifest_sha256':sha(source/'manifest.json'),'source':'explicit given text from independently verified simulated fixtures; endpoint faults are new synthetic source states',
      'wire_user_assistant_characters_excluding_schema':dict(chars),'max_conservative_encoded_length':dict(maxlen),'name_pools':NAMES,
      'task_tag_occurrences_anywhere':0,'unique_interactions_excluding_schema_permutations':len(signatures),
      'semantic_dedup':'strip all split person names; hash actual request/semantic execution/final; excludes schema permutation and unused world IDs','duplicates_excluded_without_filler':dict(excluded),
      'exposure':'parent_source_document_id is retained; underlying base fact reuse is NOT new independent source material',
      'limits':['18 grounded text-instruction types are no-call boundaries, not broad natural dialogue','11 failed interaction types are controlled simulations','model abilities untested'],
      'training_ready':False,'deployment':False,'builder_sha256':sha(__file__),'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dumps(manifest));return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=Path('data/planning-tools-course-v1/verified-v1'));p.add_argument('--out',type=Path,default=Path('data/planning-tools-course-v1/boundary-v1'))
    a=p.parse_args();build(a.source,a.out)
