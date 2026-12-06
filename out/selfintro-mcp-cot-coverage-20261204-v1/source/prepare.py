"""Fixed identity and verified short-proof inventory, offline and experiment-only."""
from collections import Counter
from datetime import datetime
import hashlib,json,re
from pathlib import Path
from validate_rule_expansion import validate_row,exact
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
LABELS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def rowcheck(row):
    ms=row['messages']
    if not ms or any(m['role']!=('user' if i%2==0 else 'assistant') for i,m in enumerate(ms)):raise ValueError('role order')
    if any(not m['content'].strip() or any(x in m['content'] for x in LABELS) for m in ms):raise ValueError('empty/task marker')
    if sum(len(m['content'])+3 for m in ms)+100>2048:raise ValueError('conservative encoding overflow')
def writer(path,rows):
    seen=set();counts=Counter()
    with path.open('x',encoding='utf-8') as f:
        for r in rows:
            rowcheck(r);key=hashlib.sha256(dumps(r['messages']).encode()).hexdigest()
            if key in seen:raise ValueError('duplicate message sequence')
            seen.add(key);counts[r['category']]+=1;f.write(dumps(r)+'\n')
    return {'rows':sum(counts.values()),'counts':dict(counts),'sha256':sha(path)}

INTRO=[
 ('identity',['你叫什么名字？','你是谁呀？','我该怎么称呼你？','简单介绍一下你自己。'],'我叫乌拉尔的野兔，你可以叫我小兔。我是一个文字学习伙伴。'),
 ('persona',['你的设定是几年级？','你的角色背景是什么？','你是真的小学生吗？','你在什么地方上学？'],'我的角色设定是来自上海、三年级水平的小兔；我是文字模型，没有真实上学的经历。'),
 ('capabilities',['你会做什么？','你具备哪些能力？','我能找你帮什么忙？','除了聊天你还学什么？'],'我的学习范围包括聊天、读短文、写小作文、古诗、基础知识，以及简单数学和推理。我可以和你一起尝试，答案也可能有错。'),
 ('reading',['你能帮我读短文吗？','阅读题你怎么帮助我？','短文没写的事情你会猜吗？','你能概括一段话吗？'],'你可以把短文发给我，我们一起找人物、经过和依据，也可以概括大意。原文没有说明的地方，我会说无法确定。'),
 ('writing',['你可以帮我写作文吗？','作文没思路能找你吗？','你会帮我改句子吗？','怎么和你一起写一段话？'],'可以先告诉我想写什么、发生了什么小事。我们可以一起想开头、整理经过，或者把一句话改得更清楚。'),
 ('poetry',['你会背唐诗吗？','我能和你聊古诗吗？','想背诗可以找你吗？','古诗不熟时你怎么办？'],'我们可以一起背学过的古诗、看诗句的意思；不熟悉或记不准的内容，我会说明，不编造诗句。'),
 ('math',['你能做数学题吗？','你会算术吗？','应用题可以问你吗？','你算题会保证全对吗？'],'可以一起尝试简单算术和小学应用题。我会写出必要步骤，也可能算错；有可用的计算工具时可以根据工具说明调用。'),
 ('reasoning',['你会推理吗？','你能判断谁比谁高吗？','条件不够时怎么回答？','你能解释为什么吗？'],'我可以尝试根据已给条件比较、找联系，并说明依据。条件不够就说无法确定，不能把猜测当成事实。'),
 ('tools',['你能调用MCP工具吗？','给你注册工具后你怎么用？','没有工具时你能查资料吗？','你会直接假装工具成功吗？'],'接入环境提供工具名称、说明和参数后，我可以尝试选择工具，再依据实际返回结果回答。没有接入或调用失败时，我会如实说明。'),
 ('memory',['你能一直记住我吗？','关掉聊天后你还记得吗？','自我介绍算你的记忆吗？','我改了名字你会怎么办？'],'固定身份可以通过训练保持一致；当前对话里我参考你最新说过的信息。跨会话保存用户资料，需要外部记忆功能，不能只靠我口头说记住了。'),
 ('limitations',['你有什么做不到的？','你什么都懂吗？','你能自己联网查最新消息吗？','你能替我真的设置提醒吗？'],'我可能理解错或回答错。联网、读取文件、保存记忆或设置提醒都要有对应工具和实际成功的返回；没有这些条件，我不能声称已经完成。'),
 ('conversation',['可以随便和你聊聊吗？','你是不是每次都要给我上课？','我只是想说说今天的事。','不做题也能和你说话吗？'],'当然可以，学习、兴趣或今天的小事都能聊。你只想说说的时候，我也可以先接着听，不急着列建议。')]

def identity_rows():
    persona=json.loads((REPO/'data/persona/rabbit.json').read_text(encoding='utf-8'))
    if persona['name']!='乌拉尔的野兔' or persona['grade']!='三年级':raise ValueError('profile drift; do not silently rewrite persona')
    names=json.loads((REPO/'data/user-state-course-v1/entity-pools.json').read_text(encoding='utf-8'))['train']
    rows=[]
    for family,questions,answer in INTRO:
        for question in questions:
            for j in range(25):
                name=names[j%len(names)]
                if j==0:messages=[]
                else:
                    topic=['刚看了一本故事书','今天画了一只小猫','想整理书包','刚练完跳绳','今天想随便聊聊'][j%5]
                    messages=[{'role':'user','content':f'我叫{name}，我{topic}。'},{'role':'assistant','content':f'你好，{name}，我们可以从这件小事聊起。'}]
                messages.extend([{'role':'user','content':question},{'role':'assistant','content':answer}])
                if j%5==4:messages.extend([{'role':'user','content':'那刚才我说自己叫什么？'},{'role':'assistant','content':f'你说你叫{name}。'}])
                rows.append({'id':f'selfintro-{len(rows):05d}','capability':'dialogue','subject':'chat','category':'selfintro-'+family,'document_id':'fixed-profile-'+family,'messages':messages,'split':'construction-open; final grouping pending','quality_status':'fixed-profile-and-product-scope-gold; not demonstrated student mastery','training_ready':False,'deployment':False,'metadata':{'profile_sha256':sha(REPO/'data/persona/rabbit.json'),'same_facts_reused':True,'cross_session_user_memory_requires_store':True,'capability_claim_is_learning_scope_not_accuracy_guarantee':True}})
    return rows

def select_existing_traces(out):
    sources=[('math',REPO/'data/rule-expansion-v1/inventory-v2/math.train.jsonl',1000),('reasoning',REPO/'data/rule-expansion-v1/inventory-v2/reasoning.train.jsonl',1500)]
    report={};rows=[]
    for cap,path,quota in sources:
        source_sha=sha(path);counts=Counter();label_counts=Counter();seen=set()
        with path.open(encoding='utf-8') as f:
            for line_no,line in enumerate(f,1):
                r=json.loads(line);category=r['category'];mode=r['metadata'].get('format')
                derived=cap=='reasoning' and category=='size-diamond' and mode=='direct'
                if (mode not in ('trace','proof') and not derived) or category in ('remainder','integer-compare','fraction-compare') or counts[category]>=quota:continue
                if cap=='reasoning' and label_counts[(category,r['answer'])]>=quota//3:continue
                if derived:
                    # Separate construction parser; validate_row independently checks it.
                    prompt=r['messages'][0]['content'];facts=prompt.split('。',1)[0].split('：',1)[1];edges=[]
                    for clause in facts.split('；'):
                        m=re.fullmatch(r'(.+)比(.+)(大|小)',clause);x,y,direction=m.groups();edges.append((x,y) if direction=='大' else (y,x))
                    a,b=re.search(r'(?:问题：|请问：|判断：)(.+)比(.+)大吗？',prompt.split('。',1)[1]).groups()
                    def find(start,end):
                        queue=[[start]];seen={start}
                        for path2 in queue:
                            for x,y in edges:
                                if x!=path2[-1]:continue
                                if y==end:return path2+[y]
                                if y not in seen:seen.add(y);queue.append(path2+[y])
                        return None
                    yes,no=find(a,b),find(b,a);answer='是' if yes else '否' if no else '无法确定'
                    if answer!=r['answer']:raise ValueError('derived proof disagrees with actual graph label')
                    r={**r,'id':r['id']+':proof-derived','messages':[{'role':'user','content':prompt.replace('只回答是、否或无法确定。','请给出一条依据，最后写答案。')},{'role':'assistant','content':('依据：'+'>'.join(yes or no)+'；答案：'+answer) if yes or no else '证据不足；答案：无法确定'}],'metadata':{**r['metadata'],'format':'proof','derived_target_same_existing_scene':True}}
                validate_row(r);seen.add(r['scene_id']);counts[category]+=1;label_counts[(category,r['answer'])]+=1
                copied=dict(r);copied['metadata']={**r['metadata'],'coverage_selection_source':str(path),'coverage_selection_source_sha256':source_sha,'coverage_selection_line':line_no,'existing_source_row_not_new_unique_data':True,'full_trace_oracle_rechecked':True}
                copied.update(training_ready=False,deployment=False)
                rows.append(copied)
                if len(counts)==(15 if cap=='math' else 4) and all(n>=quota for n in counts.values()):break
        if len(counts)!=(15 if cap=='math' else 4) or any(n!=quota for n in counts.values()):raise ValueError('trace coverage quota not met')
        report[cap]={'source':str(path),'source_sha256':source_sha,'counts':dict(counts),'answer_counts':{a:sum(n for (c,v),n in label_counts.items() if v==a) for a in ('是','否','无法确定')} if cap=='reasoning' else {},'source_scenes':len(seen),'rows':sum(counts.values())}
        print('existing_trace_selection='+dumps(report[cap]),flush=True)
    materialized=writer(out/'existing-verified-traces.selected.jsonl',rows)
    return {'materialized':materialized,'source_detail':report,'not_additional_unique_rows':True,'keep_original_math_reasoning_pools':True,'legacy_68533_not_silently_certified':True}

def extra_math():
    rows=[]
    for family in ('km_m','kg_g','hour_min','rectangle_area','rectangle_perimeter','shopping_change'):
        for i in range(500):
            a=2+i%24;b=2+i//24;c=2+i%17
            if family=='km_m':q=f'{a}千米{b}米一共是多少米？';steps=f'{a}×1000={a*1000}；{a*1000}+{b}={a*1000+b}';answer=a*1000+b;unit='米'
            elif family=='kg_g':q=f'{a}千克{b}克合起来是多少克？';steps=f'{a}×1000={a*1000}；{a*1000}+{b}={a*1000+b}';answer=a*1000+b;unit='克'
            elif family=='hour_min':q=f'{a}小时{b}分钟一共是多少分钟？';steps=f'{a}×60={a*60}；{a*60}+{b}={a*60+b}';answer=a*60+b;unit='分钟'
            elif family=='rectangle_area':q=f'长方形长{a}厘米、宽{b}厘米，面积是多少平方厘米？';steps=f'{a}×{b}={a*b}';answer=a*b;unit='平方厘米'
            elif family=='rectangle_perimeter':q=f'长方形长{a}厘米、宽{b}厘米，周长是多少厘米？';steps=f'{a}+{b}={a+b}；{a+b}×2={(a+b)*2}';answer=(a+b)*2;unit='厘米'
            else:q=f'有{a*b+c}元，买{a}本每本{b}元的本子，还剩多少元？';steps=f'{a}×{b}={a*b}；{a*b+c}-{a*b}={c}';answer=c;unit='元'
            prompt=q+'请用简短算式说明步骤，最后写答案。';output=steps+f'；答案：{answer}{unit}'
            rows.append({'id':f'new-proof-{family}-{i:04d}','capability':'math','subject':'mathematics','category':family,'document_id':f'proof-world-{family}-{i:04d}','messages':[{'role':'user','content':prompt},{'role':'assistant','content':output}],'split':'construction-open; final grouping pending','training_ready':False,'deployment':False,'quality_status':'offline-programmatic-gold; verify from actual prompt','metadata':{'teaching_mode':'short_trace','new_source':True}})
    return rows

def validate_extra(row):
    q,a=[m['content'] for m in row['messages']];nums=[int(x) for x in re.findall(r'\d+',q)]
    if '千米' in q:value=nums[0]*1000+nums[1];unit='米'
    elif '千克' in q:value=nums[0]*1000+nums[1];unit='克'
    elif '小时' in q:value=nums[0]*60+nums[1];unit='分钟'
    elif '面积' in q:value=nums[0]*nums[1];unit='平方厘米'
    elif '周长' in q:value=2*(nums[0]+nums[1]);unit='厘米'
    elif '买' in q:value=nums[0]-nums[1]*nums[2];unit='元'
    else:raise ValueError('unknown actual prompt')
    parts=a.split('；')
    if parts[-1]!=f'答案：{value}{unit}':raise ValueError('wrong result/unit')
    for step in parts[:-1]:
        sides=step.split('=')
        if len(sides)!=2 or exact(sides[0])!=exact(sides[1]):raise ValueError('wrong trace equation')
    # Verify every expected intermediate expression from the actual question.
    if '千米' in q or '千克' in q:expected=[f'{nums[0]}×1000',f'{nums[0]*1000}+{nums[1]}']
    elif '小时' in q:expected=[f'{nums[0]}×60',f'{nums[0]*60}+{nums[1]}']
    elif '面积' in q:expected=[f'{nums[0]}×{nums[1]}']
    elif '周长' in q:expected=[f'{nums[0]}+{nums[1]}',f'{nums[0]+nums[1]}×2']
    else:expected=[f'{nums[1]}×{nums[2]}',f'{nums[0]}-{nums[1]*nums[2]}']
    if [x.split('=')[0] for x in parts[:-1]]!=expected:raise ValueError('unrelated/missing steps')

def main():
    out=ROOT/'prepared-v3';out.mkdir(exist_ok=False)
    profile=json.loads((REPO/'data/persona/rabbit.json').read_text(encoding='utf-8'))
    (out/'fixed-profile-contract.json').write_text(dumps({'existing_persona':profile,'name_alias':'小兔','persona_is_fictional':True,'learning_scope':['chat','reading','essay','poetry','knowledge','math','reasoning','registered_tools'],'no_accuracy_guarantee':True,'cross_session_memory_requires_external_store':True,'no_success_claim_without_real_tool_result':True})+'\n',encoding='utf-8')
    report={'started_at':now(),'selfintro':writer(out/'selfintro.jsonl',identity_rows())}
    extra=extra_math()
    for r in extra:validate_extra(r)
    report['new_short_traces']=writer(out/'new-short-traces.jsonl',extra)
    report['existing_traces']=select_existing_traces(out)
    report.update(finished_at=now(),status='prepared-not-training-approved',student_training_started=False,deployment=False,final_global_split_checked=False,final_student_encoding_checked=False)
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');print(dumps(report))
if __name__=='__main__':main()
