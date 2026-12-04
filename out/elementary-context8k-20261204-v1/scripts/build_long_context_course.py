"""Exact, original long-context controls; no teacher calls or task tags."""
import copy,collections,json,random,re,sys
from pathlib import Path
from course_row_contract import canonical,digest,sha,checked_messages,adapt_wire,restore_wire
from train_comprehensive_course import encode_dialog,persona_prefix
from context8k_runtime import targeted_encoding
ROOT=Path(__file__).resolve().parents[1];OLD=ROOT.parents[1]/'out/elementary-training-prep-20261204-v1'
VOCAB=json.loads((ROOT/'reference/vocabulary.json').read_text());ENC={c:i+2 for i,c in enumerate(VOCAB)}
PREFIX=persona_prefix(json.loads((ROOT/'reference/persona.json').read_text()))
EVENTS=[('图书馆','归还借来的书','蓝色书包'),('操场','参加体育活动','红色水杯'),('教室','参加读书活动','绿色本子'),('厨房','帮助家人准备午饭','黄色盘子'),('公园','观察树叶和花朵','白色画纸'),('客厅','和家人一起读故事','紫色故事书'),('书房','完成老师布置的作业','黑色铅笔盒'),('学校','参加班级活动','橙色书包')]
DAYS=['周一','周二','周三','周四','周五','周六','周日'];PLACES=[e[0] for e in EVENTS];COLORS=['红色','蓝色','绿色','黄色','白色','黑色','紫色','橙色']
def length(row):return len(targeted_encoding(encode_dialog,row,ENC,PREFIX)[0])-1
def finish(row,target,append):
    gap=target-length(row)
    if gap<12:raise ValueError('insufficient identifier room')
    note='本册编号：'+''.join(str((i*7+3)%10) for i in range(gap-6))+'。'
    assert len(note)==gap;append(note)
    if length(row)!=target:raise ValueError('long row length is not exact')
    checked_messages(row['messages']);return row
def base(cap,split,index,parent):
    return dict(schema='tinygpt-course-row-v1',id=f'context8k:{cap}:{split}:{index:06}',capability=cap,category='long-'+cap,split=split,source_document_id=parent,fact_id=parent,source_origin_class='new',training_ready=False,metadata={'generator':'original-programmatic-long-context-v1','no_teacher_used':True})
def reading_rows(split,n):
    letter={'train':'t','opened-dev':'d','sealed':'s'}[split]
    for doc in range(n//4):
        target=[2048,4096,6144,8192][doc%4];rng=random.Random(20261204+doc+ord(letter)*10000);facts=[];text='下面是读书小组的活动记录，请只根据记录回答问题。'
        while len(text)<target-500:
            j=len(facts);person=f'成员{letter}{doc*200+j:06}';place,cause,item=rng.choice(EVENTS);day=rng.choice(DAYS)
            sentence=f'记录{j:04}：{person}在{day}上午带着{item}去了{place}，因为要{cause}。';facts.append((person,place,cause,day));text+=sentence
        which=rng.randrange(len(facts));person,place,cause,day=facts[which]
        questions=[('这位同学叫什么？',person),('这位同学去了哪里？',place),('这位同学为什么去那里？',cause),('这位同学几岁？','记录里没有说明，无法确定。')]
        for kind,(q,a) in enumerate(questions):
            row=base('reading',split,doc*4+kind,f'long-reading:{split}:{doc:06}');row['messages']=[dict(role='user',content=text+f'按记录{which:04}回答：'+q),dict(role='assistant',content=a)]
            row['answer_spans']=[dict(message_index=1,start=0,end=len(a))]
            finish(row,target,lambda note:row['messages'][0].update(content=row['messages'][0]['content']+note))
            # Re-read the actual record, independently of stored generation values.
            match=re.search(r'记录'+f'{which:04}'+r'：(.+?)在(.+?)上午带着(.+?)去了(.+?)，因为要(.+?)。',row['messages'][0]['content'])
            expected=[match[1],match[4],match[5],'记录里没有说明，无法确定。'][kind]
            if expected!=row['messages'][-1]['content']:raise ValueError('reading oracle mismatch')
            row['metadata'].update(question_kind=kind,length_inputs=target,oracle='actual-record-text-v1');yield row
def memory_answer(messages):
    first=messages[0]['content'];m=re.search(r'我叫(.+?)。我的朋友叫(.+?)。他的书包是(.+?)，放在(.+?)。我们约好(.+?)去(.+?)。',first)
    if not m:raise ValueError('memory setup grammar')
    user,friend,color,place,day,destination=m.groups()
    for item in messages[2:-1:2]:
        text=item['content']
        if match:=re.search(r'更正一下，我那位朋友的书包现在放在(.+?)。',text):place=match[1]
        if match:=re.search(r'约定也改成(.+?)去(.+?)。',text):day,destination=match.groups()
        if match:=re.search(r'朋友的名字说错了，应该叫(.+?)。',text):friend=match[1]
    q=messages[-2]['content']
    options={'我叫什么名字？':'你叫'+user+'。','我那位朋友，他叫什么名字？':'你的朋友叫'+friend+'。','我那位朋友，刚才说的那个书包现在放在哪里？':'在'+place+'。','我那位朋友的书包是什么颜色？':'书包是'+color+'的。','我们最后约好什么时候去哪里？':'约好'+day+'去'+destination+'。'}
    return options[q]
def memory_rows(split,n):
    letter={'train':'t','opened-dev':'d','sealed':'s'}[split]
    for i in range(n):
        rng=random.Random(47110+i+ord(letter)*10000);target=[2048,4096,6144,8192][i%4]
        user=f'成员{letter}{800000+i*2:06}';friend=f'成员{letter}{800001+i*2:06}';color=rng.choice(COLORS);place=rng.choice(PLACES);day=rng.choice(DAYS);destination=rng.choice(PLACES)
        ms=[dict(role='user',content=f'我叫{user}。我的朋友叫{friend}。他的书包是{color}，放在{place}。我们约好{day}去{destination}。'),dict(role='assistant',content='好的，我记住这些信息了。')]
        corrected=False;j=0
        while sum(len(m['content'])+3 for m in ms)<target-650:
            if not corrected and sum(len(m['content']) for m in ms)>target//3:
                change=f'更正一下，我那位朋友的书包现在放在{rng.choice([p for p in PLACES if p!=place])}。约定也改成{rng.choice(DAYS)}去{rng.choice(PLACES)}。'
                if i%2:change+=f'朋友的名字说错了，应该叫成员{letter}{900000+i:06}。'
                ms.extend([dict(role='user',content=change),dict(role='assistant',content='好的，以你这次更正的信息为准。')]);corrected=True;continue
            if j%2:
                a,b=rng.randint(1,99),rng.randint(1,99);q=f'再练一道算术：{a}加{b}等于多少？';a='等于'+str(a+b)+'。'
            else:q=f'另记一条：成员{letter}{300000+i*200+j:06}的书包是{rng.choice(COLORS)}，放在{rng.choice(PLACES)}。';a='这一条也记录好了。'
            ms.extend([dict(role='user',content=q),dict(role='assistant',content=a)]);j+=1
        q=['我叫什么名字？','我那位朋友，他叫什么名字？','我那位朋友，刚才说的那个书包现在放在哪里？','我那位朋友的书包是什么颜色？','我们最后约好什么时候去哪里？'][i%5]
        ms.extend([dict(role='user',content=q),dict(role='assistant',content='待核对')]);ms[-1]['content']=memory_answer(ms)
        row=base('user_state',split,i,f'long-memory:{split}:{i:06}');row['messages']=ms;last=len(ms)-1;row['supervised_message_indices']=[last];row['answer_spans']=[dict(message_index=last,start=0,end=len(ms[-1]['content']))]
        finish(row,target,lambda note:ms[0].update(content=ms[0]['content']+note))
        if ms[-1]['content']!=memory_answer(ms):raise ValueError('memory oracle mismatch')
        row['metadata'].update(length_inputs=target,oracle='actual-user-state-update-v1',history_target_only=True);yield row
def tool_rows(split,n):
    path=OLD/'package'/('train/tools.new.jsonl' if split=='train' else split+'/tools.jsonl')
    selected=[json.loads(s) for s in path.open(encoding='utf-8')][:n]
    if len(selected)!=n:raise ValueError('insufficient independently split tool rows')
    for i,source in enumerate(selected):
        row=copy.deepcopy(source);row.update(base('tools',split,i,'long-tools:'+source['source_document_id']));row['fact_id']=source['fact_id'];wire=row['wire_messages'];context=json.loads(wire[0]['content']);original=copy.deepcopy(context['tools']);names=[t['name'] for t in original];context['registry_note']='';wire[1]['content']+='本次只使用工具'+ '、'.join(names)+'，其余注册项属于其他任务。'
        target=[2048,4096,6144,8192][i%4];rng=random.Random(92130+i+len(split)*2000)
        def update():
            wire[0]['content']=canonical(context);row['messages'],mapping=adapt_wire(wire);row['metadata']['adapter_map']=mapping
        update()
        while length(row)>target-120:target+=2048
        if target>8192:raise ValueError('source tool row too long')
        j=0
        while True:
            extra=copy.deepcopy(rng.choice(original));extra['name']='registry_'+str(j);context['tools'].insert(rng.randrange(len(context['tools'])+1),extra);update()
            if length(row)>target-120:context['tools'].remove(extra);update();break
            j+=1
        gap=target-length(row);context['registry_note']=''.join(str((k*3+i)%10) for k in range(gap));update()
        if length(row)!=target or restore_wire(row['messages'],row['metadata']['adapter_map'])!=wire:raise ValueError('tool context binding/length mismatch')
        row['metadata'].update(length_inputs=target,oracle='source-verified-wire-with-registry-distractors-v1',source_input_sha256=sha(path),source_input_line=i+1)
        if 'tool_schemas' in row:row['tool_schemas']=context['tools']
        yield row
def main():
    stage=ROOT/'long-course-v2';stage.mkdir();registry={};files={};stats={}
    for split,n in [('train',512),('opened-dev',64),('sealed',64)]:
        for cap,builder in [('reading',reading_rows),('user_state',memory_rows),('tools',tool_rows)]:
            rows=list(builder(split,n));raw=stage/(cap+'.'+split+'.source.jsonl');raw.write_text(''.join(canonical(r)+'\n' for r in rows),encoding='utf-8');source_sha=sha(raw);registry[source_sha]={'path':str(raw.resolve()),'paths':[str(raw.resolve())],'replay_class':'new'}
            out=stage/(cap+'.'+split+'.jsonl')
            with out.open('x',encoding='utf-8') as stream:
                for line,row in enumerate(rows,1):
                    row['package_source']={'path':str(raw.resolve()),'sha256':source_sha,'line':line,'original_row_sha256':digest(row)};checked_messages(row['messages']);stream.write(canonical(row)+'\n')
            key=cap+'.'+split;files[key]={'path':str(out.relative_to(ROOT)).replace('\\','/'),'sha256':sha(out),'rows':n,'capability':cap,'replay_class':'new'};stats[key]=dict(collections.Counter(length(r) for r in rows));print('built='+key+' rows='+str(n)+' lengths='+str(stats[key]),flush=True)
    (stage/'manifest.json').write_text(json.dumps({'files':files,'source_registry':registry,'lengths':stats,'deployment':False,'note':'Original 545008 rows remain separate and unchanged. Long controls are programmatic and are not proof of natural language mastery.'},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
