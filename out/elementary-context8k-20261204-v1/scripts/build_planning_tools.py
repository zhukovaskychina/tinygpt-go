"""Deterministic OFFLINE simulated elementary planning traces. Never runtime routing."""
import argparse
import hashlib
import json
from pathlib import Path
import random
from collections import Counter


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(dumps(x).encode('utf-8')).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


FAMILIES=('stock','price','search','schedule','search_stock','search_price','total','change','reserve','clarify','correct','failure','no_tool','unavailable')
TOPICS=('动物观察','校园植物','手工折纸','传统节日','儿童文学','星空入门','汉字故事','交通安全','体育游戏','自然笔记','绘画入门','音乐故事')
NAMES={'train':['小岚','小禾','小朵','小舟','小橙','小竹','小萌','小榆'],
       'opened-dev':['小泉','小桐','小鹿','小麦','小帆','小杏','小蓉','小芸'],
       'sealed':['小瑜','小棠','小莲','小沐','小芋','小柳','小芽','小荷']}
SPECS={
 'search':(('find_book','search_books','catalog_lookup'),('按主题和年级检索模拟图书目录，返回图书编号和书名。','根据主题、年级寻找模拟目录中唯一符合条件的图书。'),{'topic':'string','grade':'integer'}),
 'stock':(('book_stock','check_inventory','available_copies'),('查询模拟图书编号对应的可借数量。','读取某本模拟图书目前的库存本数。'),{'book_id':'string'}),
 'price':(('book_price','lookup_price','unit_cost'),('查询模拟图书编号对应的单价，单位元。','读取模拟图书每本需要多少元。'),{'book_id':'string'}),
 'multiply':(('multiply_numbers','product','times'),('计算两个非负整数相乘的结果。','求两个非负整数的乘积。'),{'left':'integer','right':'integer'}),
 'subtract':(('subtract_numbers','difference','minus'),('计算两个整数相减的结果。','求left减去right的差。'),{'left':'integer','right':'integer'}),
 'reserve':(('reserve_book','make_reservation','book_hold'),('为学生预约指定数量的模拟图书；库存不足时失败。','模拟登记借书预约，需要图书编号、数量和学生姓名。'),{'book_id':'string','quantity':'integer','student':'string'}),
 'schedule':(('club_schedule','lookup_activity','day_plan'),('查询指定星期的模拟课后活动、地点和时间。','读取某个星期的模拟课外活动安排。'),{'day':'string'}),
 'weather':(('simulated_weather','weather_lookup','city_forecast'),('查询指定城市的模拟天气记录；可能返回服务失败。','读取城市的虚构天气夹具，不是实时天气。'),{'city':'string'}),
}
PROTOCOL={'call':'{"call_id":"c1","name":"工具名称","arguments":{}}','parameters':'所有列出参数必填且不许多余键','final':'自然中文答复后EOS，不再调用','environment':'离线模拟，无外部操作'}


def schemas_for(seed,needed):
    rng=random.Random(seed);kinds=list(dict.fromkeys(needed));target=max(3,len(kinds)+1)
    for k in rng.sample(list(SPECS),len(SPECS)):
        if len(kinds)>=target:break
        if k not in kinds:kinds.append(k)
    result=[];mapping={}
    for kind in kinds:
        names,descs,params=SPECS[kind];name=rng.choice(names);mapping[kind]=name
        result.append({'name':name,'description':rng.choice(descs),'parameters':params})
    rng.shuffle(result);return result,mapping


def execute(kind,args,world,state):
    """Actual local execution for builder traces; validator has an independent implementation."""
    if kind=='search':
        hits=[b for b in world['books'] if b['topic']==args['topic'] and b['grade']==args['grade']]
        return {'ok':True,'book_id':hits[0]['book_id'],'title':hits[0]['title']} if len(hits)==1 else {'ok':False,'error':'not_found'}
    if kind in ('stock','price','reserve'):
        b=next((b for b in world['books'] if b['book_id']==args['book_id']),None)
        if b is None:return {'ok':False,'error':'not_found'}
        if kind=='stock':return {'ok':True,'available':b['available']}
        if kind=='price':return {'ok':True,'unit_price':b['unit_price']}
        if args['quantity']>b['available'] or args['quantity']<1:return {'ok':False,'error':'insufficient_stock'}
        state['reserved']=args['quantity']
        return {'ok':True,'reservation_id':'R'+world['world_id'].split('-')[-1],'quantity':args['quantity']}
    if kind=='multiply':return {'ok':True,'value':args['left']*args['right']}
    if kind=='subtract':return {'ok':True,'value':args['left']-args['right']}
    if kind=='schedule':return dict(ok=True,**world['schedule'][args['day']])
    if kind=='weather':
        record=world['weather'].get(args['city'])
        if record is None:return {'ok':False,'error':'not_found'}
        return {'ok':False,'error':'service_unavailable'} if not record['available'] else {'ok':True,'weather':record['weather']}
    raise ValueError(kind)


def adapt_wire(wire):
    """Go has only alternating user/assistant. Explicit carriers preserve every wire field."""
    if [w['role'] for w in wire[:2]]!=['system','user']:raise ValueError('system/user prefix required')
    messages=[{'role':'user','content':dumps({'schema_context':wire[0]['content'],'user_message':wire[1]['content']})}]
    mapping=[{'wire_role':'system+user','wire_indices':[0,1],'carrier':'schema-user-v1'}]
    for i,w in enumerate(wire[2:],2):
        if w['role']=='tool':
            messages.append({'role':'user','content':dumps({'tool_result':w['content'],'tool_call_id':w['tool_call_id'],'name':w['name']})})
            mapping.append({'wire_role':'tool','wire_indices':[i],'carrier':'tool-result-v1'})
        else:
            messages.append({'role':w['role'],'content':w['content']});mapping.append({'wire_role':w['role'],'wire_indices':[i],'carrier':'identity'})
    return messages,mapping


def restore_wire(messages,mapping):
    wire=[]
    for m,meta in zip(messages,mapping):
        if meta['carrier']=='schema-user-v1':
            p=json.loads(m['content']);wire.extend([{'role':'system','content':p['schema_context']},{'role':'user','content':p['user_message']}])
        elif meta['carrier']=='tool-result-v1':
            p=json.loads(m['content']);wire.append({'role':'tool','content':p['tool_result'],'tool_call_id':p['tool_call_id'],'name':p['name']})
        else:wire.append({'role':m['role'],'content':m['content']})
    return wire


def make_scene(index,split,family):
    split_no={'train':0,'opened-dev':1,'sealed':2}[split];global_no=split_no*100000+index
    rng=random.Random(91873+global_no*17);topic=rng.choice(TOPICS);grade=1+rng.randrange(6)
    student=rng.choice(NAMES[split]);bid=f'B{global_no:06d}';quantity=1+rng.randrange(8);price=2+rng.randrange(39)
    available=quantity+rng.randrange(1,18)
    if family=='unavailable':available=rng.randrange(quantity)
    activity_index=rng.randrange(4);day=rng.choice(('周一','周二','周三','周四','周五'))
    world={'world_id':f'world-{split}-{global_no:06d}','books':[
      {'book_id':bid,'title':f'《{topic}小读本{global_no:06d}》','topic':topic,'grade':grade,'unit_price':price,'available':available},
      {'book_id':f'D{global_no:06d}','title':f'《别的主题读本{global_no:06d}》','topic':TOPICS[(TOPICS.index(topic)+1)%len(TOPICS)],'grade':grade,'unit_price':price+3,'available':0}],
      'schedule':{day:{'activity':['绘画','合唱','跳绳','阅读'][activity_index]+'小组','location':['美术室','音乐室','操场','阅览室'][activity_index],
                         'time':f'{15+rng.randrange(2)}点{rng.choice((10,20,30,40,50))}分'}}}
    budget=quantity*price+rng.randrange(1,50);city=['春苗城','青禾城','小溪城'][index%3]
    world['weather']={city:{'available':False}}
    find={'topic':topic,'grade':grade};known={'book_id':bid};req=[];preface=[]
    if family=='stock':q=f'请帮{student}查一下编号{bid}的图书目前可借几本。';req=[('stock',known)]
    elif family=='price':q=f'请帮{student}查一下编号{bid}的图书每本多少元。';req=[('price',known)]
    elif family=='search':q=f'请给{student}找一本适合{grade}年级的{topic}图书，告诉我书名和编号。';req=[('search',find)]
    elif family=='schedule':q=f'请帮{student}查{day}的课后活动，告诉我活动、地点和时间。';req=[('schedule',{'day':day})]
    elif family in ('search_stock','search_price','reserve','unavailable'):
        if family=='search_stock':ending='再查它目前可借几本。'
        elif family=='search_price':ending='再查它每本多少元。'
        else:ending=f'如果够借，就帮我预约{quantity}本；不够请如实告诉我。'
        q=f'请给{student}找一本适合{grade}年级的{topic}图书，'+ending;req=[('search',find)]
    elif family in ('total','change'):
        q=f'{student}想买编号{bid}的图书{quantity}本，请先查单价，再计算总价。'
        if family=='change':q+=f'我付{budget}元，请再算应找回多少元。'
        req=[('price',known)]
    elif family=='clarify':
        q=f'{student}想买编号{bid}的图书，请先问清数量，再查单价并计算总价。'
        preface=[('assistant','你想买几本？'),('user',f'我想买{quantity}本。')];req=[('price',known)]
    elif family=='correct':
        old=quantity+1;q=f'{student}想买编号{bid}的图书{old}本，不过先别查也别算，等我确认数量。'
        preface=[('assistant','好的，我先等你确认数量。'),('user',f'改成{quantity}本，请查单价并计算总价。')];req=[('price',known)]
    elif family=='failure':q=f'请帮{student}查询{city}的模拟天气记录，服务失败就直接告诉我，别猜天气。';req=[('weather',{'city':city})]
    elif family=='no_tool':q=f'{student}今天把借来的书按时还了，请用一句话鼓励我，不用查询。'
    else:raise ValueError(family)
    needed=[k for k,_ in req]
    if family in ('search_stock','reserve','unavailable'):needed+=['stock']
    if family=='search_price':needed+=['price']
    if family in ('total','change','clarify','correct'):needed+=['multiply']
    if family=='change':needed+=['subtract']
    if family=='reserve':needed+=['reserve']
    schemas,names=schemas_for(global_no+712,needed)
    wire=[{'role':'system','content':dumps({'tools':schemas,'protocol':PROTOCOL})},{'role':'user','content':q}]
    wire.extend({'role':role,'content':content} for role,content in preface)
    executed=[];state={}
    def run(kind,args):
        call_id=f'c{len(executed)+1}';result=execute(kind,args,world,state)
        wire.append({'role':'assistant','content':dumps({'call_id':call_id,'name':names[kind],'arguments':args})})
        wire.append({'role':'tool','tool_call_id':call_id,'name':names[kind],'content':dumps(result)})
        executed.append({'kind':kind,'arguments':args,'result':result});return result
    last=None
    for kind,args in req:last=run(kind,args)
    if family in ('search_stock','reserve','unavailable'):last=run('stock',{'book_id':last['book_id']})
    if family=='search_price':last=run('price',{'book_id':last['book_id']})
    if family in ('total','change','clarify','correct'):
        last=run('multiply',{'left':last['unit_price'],'right':quantity})
        if family=='change':last=run('subtract',{'left':budget,'right':last['value']})
    if family=='reserve':last=run('reserve',{'book_id':executed[0]['result']['book_id'],'quantity':quantity,'student':student})
    if family in ('stock','search_stock'):final=f'这本图书目前可借{last["available"]}本。'
    elif family in ('price','search_price'):final=f'这本图书每本{last["unit_price"]}元。'
    elif family=='search':final=f'找到{last["title"]}，编号是{last["book_id"]}。'
    elif family=='schedule':final=f'{day}的课后活动是{last["activity"]}，地点在{last["location"]}，时间是{last["time"]}。'
    elif family in ('total','clarify','correct'):final=f'{quantity}本图书一共{last["value"]}元。'
    elif family=='change':final=f'图书总价{executed[-2]["result"]["value"]}元，应找回{last["value"]}元。'
    elif family=='reserve':final=f'已为{student}预约{quantity}本图书，预约编号是{last["reservation_id"]}。'
    elif family=='unavailable':final=f'这本图书目前只有{last["available"]}本，不够预约{quantity}本，未办理预约。'
    elif family=='failure':final='模拟天气服务暂时不可用，我没有查到天气，不能猜测。'
    else:final='你按时归还图书，认真守约，做得很好。'
    wire.append({'role':'assistant','content':final});messages,adapter=adapt_wire(wire)
    scene_id=f'planning-{split}-{global_no:06d}';fact_id='planning-fact-'+digest(world)
    row={'id':scene_id,'scene_id':scene_id,'source_document_id':world['world_id'],'document_id':world['world_id'],
      'fact_id':fact_id,'source_fact_ids':['book:'+b['book_id'] for b in world['books']],
      'source_world_sha256':digest(world),'split':split,'capability':'tools','subject':'tools','category':'planning-'+family,
      'family':family,'natural_user_input':q,'tool_schemas':schemas,'wire_messages':wire,'messages':messages,
      'metadata':{'adapter':'lossless-go-carriers-v1','adapter_map':adapter,'synthetic':True,'wire_roles_preserved':True,
          'not_ordinary_chat':True,'expected_calls':len(executed),'expected_stop':'EOS_after_final_assistant',
          'exposure_unit':'one unique source_document_id per scene; no replay duplicates for scale'},
      'oracle_trace':executed,'source':'project-original-offline-simulated-tools','deployment':False}
    if restore_wire(messages,adapter)!=wire:raise AssertionError('adapter lost wire information')
    return row,world


def build(out,train=36000,dev=1800,sealed=1800):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);counts=Counter();lengths=Counter();chars=Counter();wire_chars=Counter();schema_chars=Counter();tool_chars=Counter();steps=Counter();names={};world_ids=set();fact_ids=set();semantic_scenes=set();dedup_reassigned=Counter()
    for split,count in [('train',train),('opened-dev',dev),('sealed',sealed)]:
        with (out/(split+'.jsonl')).open('x',encoding='utf-8',newline='\n') as f,(out/(split+'.worlds.jsonl')).open('x',encoding='utf-8',newline='\n') as w:
            for index in range(count):
                family=FAMILIES[index%len(FAMILIES)];r,world=make_scene(index,split,family)
                # Schema permutations and unused fixture IDs do not make a new interaction.
                signature=digest({'request':r['natural_user_input'],'trace':r['oracle_trace'],'final':r['wire_messages'][-1]['content']})
                if signature in semantic_scenes:
                    dedup_reassigned[split+':'+family]+=1;family='stock';r,world=make_scene(index,split,family)
                    signature=digest({'request':r['natural_user_input'],'trace':r['oracle_trace'],'final':r['wire_messages'][-1]['content']})
                if signature in semantic_scenes:raise AssertionError('duplicate semantic interaction')
                semantic_scenes.add(signature)
                if world['world_id'] in world_ids or r['fact_id'] in fact_ids:raise AssertionError('scene/fact reused')
                world_ids.add(world['world_id']);fact_ids.add(r['fact_id'])
                f.write(dumps(r)+'\n');w.write(dumps(world)+'\n');counts[split+':'+family]+=1
                n=100+sum(len(m['content'])+3 for m in r['messages']);lengths[split]=max(lengths[split],n);chars[split]+=sum(len(m['content']) for m in r['messages'])
                wire_chars[split]+=sum(len(m['content']) for m in r['wire_messages'] if m['role'] in ('user','assistant'))
                schema_chars[split]+=len(r['wire_messages'][0]['content']);tool_chars[split]+=sum(len(m['content']) for m in r['wire_messages'] if m['role']=='tool')
                steps[split+':'+str(r['metadata']['expected_calls'])]+=1
                if n>2048:raise ValueError(f'{r["id"]} exceeds context: {n}')
        names[split]=NAMES[split]
    manifest={'schema':'planning-tools-course-v1','training_ready':False,'deployment':False,'training_performed':False,
       'rows':{'train':train,'opened-dev':dev,'sealed':sealed},'family_counts':dict(counts),'max_conservative_encoded_length':dict(lengths),
       'adapter_message_characters_including_repeated_schema':dict(chars),'wire_user_assistant_characters_excluding_schema_tool_carriers':dict(wire_chars),
       'schema_context_characters':dict(schema_chars),'tool_result_characters':dict(tool_chars),'calls_per_scene':dict(steps),
       'name_pools':names,'schema_name_variants':{k:list(v[0]) for k,v in SPECS.items()},
       'semantic_scene_dedup':'hash(request, semantic executed trace, final) excludes schema names/order and unused world IDs',
       'duplicate_interactions_reassigned_to_new_stock_facts':dict(dedup_reassigned),
       'source':'deterministic synthetic simulated worlds, no real reservation/weather/external side effects',
       'isolation':'scene/world/fact/book ID and person pools disjoint by split; sealed text not used in training',
       'protocol':PROTOCOL,'lossless_adapter':'schema-context+user carrier and tool-result carrier; adapter_map.wire_role records original role',
       'exposure':'one row and one world per scene; source_document_id/fact_id/source_fact_ids ledger; final course tools loss share=4%, not automatic full inclusion',
       'limits':['controlled template course, not open-ended real-world tool mastery','all schema context and results are input-only; assistant calls and final reply supervised','not a model evaluation; independent oracle/mutation gates required'],
       'builder_sha256':sha(__file__),'files':{p.name:sha(p) for p in out.iterdir() if p.is_file()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(dumps(manifest));return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path('data/planning-tools-course-v1'));p.add_argument('--train',type=int,default=36000);p.add_argument('--dev',type=int,default=1800);p.add_argument('--sealed',type=int,default=1800)
    a=p.parse_args();build(a.out,a.train,a.dev,a.sealed)
