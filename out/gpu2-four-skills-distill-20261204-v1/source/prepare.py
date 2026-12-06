"""Frozen synthetic inputs only; no student training or existing-data writes."""
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def dumps(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(name, rows):
    p=ROOT/'inputs'/name
    with p.open('x',encoding='utf-8') as f:
        for r in rows: f.write(dumps(r)+'\n')
    return {'rows':len(rows),'sha256':sha(p)}

def prepare():
    (ROOT/'inputs').mkdir(parents=True,exist_ok=False)
    rng=random.Random(20261204)
    # Only pre-existing training names; no sealed-name pool is opened.
    repo=ROOT.parents[1]
    pool=json.loads((repo/'data/user-state-course-v1/entity-pools.json').read_text(encoding='utf-8'))['train']
    dialogs=[]
    pets=['小狗','小猫','小兔','小乌龟','小仓鼠','小鹦鹉']
    things=['水壶','铅笔盒','笔记本','雨伞','书包','围巾']
    places=['图书角','教室后门','操场入口','美术教室','学校门口','走廊尽头']
    for i in range(1200):
        me,friend=rng.sample(pool,2); old,new=rng.sample(['豆豆','团团','米粒','年糕','栗子','芝麻','汤圆','小麦','果冻','布丁','花卷','奶糖'],2)
        pet=rng.choice(pets);thing=rng.choice(things);p1,p2=rng.sample(places,2)
        day=rng.choice(['周一','周二','周三','周四','周五']); t1,t2=rng.sample(['四点','四点半','五点','五点半'],2)
        kind=i%4
        if kind==0:
            users=[f'我叫{me}，我家的{pet}叫{old}。',f'我的朋友{friend}今天给它画了一张画。',f'我给{pet}改名叫{new}了，我的名字不变。','它现在叫什么？','刚才画画的人叫什么？','请分别说出我的名字和宠物现在的名字。']
            checks={4:{'include':[new],'exclude':[old]},5:{'include':[friend]},6:{'include':[me,new],'exclude':[old]}}
        elif kind==1:
            users=[f'我叫{me}。{thing}原来放在{p1}。',f'{friend}帮我把它拿到了{p2}。','我现在要拿刚才那个东西。','它现在在哪里？','你说的是我的什么东西？','请一句话告诉我，该去哪里拿什么。']
            checks={4:{'include':[p2],'exclude':[p1]},5:{'include':[thing]},6:{'include':[p2,thing],'exclude':[p1]}}
        elif kind==2:
            users=[f'我和{friend}约好{day}{t1}在{p1}见面。','我们准备交换读过的故事书。',f'时间改到{t2}，地点改到{p2}，星期不变。','我们现在约的是什么时候？','地点在哪里？','帮我复述最新约定，包含人、星期、时间和地点。']
            checks={4:{'include':[day,t2]},5:{'include':[p2],'exclude':[p1]},6:{'include':[friend,day,t2,p2],'exclude':[p1]}}
        else:
            users=[f'我叫{me}。{friend}借走了我的{thing}。','他答应下次见面还给我。','刚才说的“他”指谁？',f'我记错了，借走{thing}的其实是{pool[(i+7)%len(pool)]}，不是{friend}。','那现在是谁借走了什么？','我什么时候能拿回来？我只告诉过你“下次见面”。']
            newer=pool[(i+7)%len(pool)]
            if newer==friend: users[3]=f'我确认借走{thing}的是{newer}。'
            checks={3:{'include':[friend]},5:{'include':[newer,thing]},6:{'include':['下次见面'],'forbid_digits':True}}
        dialogs.append({'id':f'g2-dialog-{i:05d}','capability':'user_state','family':kind,'users':users,'checks':checks,'source_scope':'controlled fictional trajectory; variants are not independent knowledge facts'})
    knowledge=[]
    topics={
      '语文':['近义词与反义词','词语在句子中的意思','标点使用','完整句与语序','礼貌表达','比喻和拟人','病句修改','句子主意与细节','成语的适用语境','说明与叙述'],
      '科学':['植物生长','动物与环境','水的状态变化','光和影子','声音传播','磁铁与材料','简单电路与安全','天气观测','太阳地球与月亮','物体运动与力'],
      '生活':['洗手与卫生','食品保存','交通规则','用电安全','火灾求助','整理学习用品','节约用水','垃圾分类的一般原则','保护眼睛','运动与休息'],
      '社会':['地图方向','公共场所规则','劳动分工','中国传统节日','四季与生活','信息来源与核实','尊重隐私','集体协作','借物与守约','爱护公共物品']}
    angles=['解释一个基本概念','辨别一个常见误解','比较两种相关情况','说明一种做法的原因','选择一个合理做法']
    for grade in range(1,7):
        for subject,ts in topics.items():
            for topic in ts:
                for angle in angles:
                    i=len(knowledge)
                    knowledge.append({'id':f'g2-knowledge-{i:05d}','capability':'knowledge','grade':grade,'subject':subject,'topic':topic,'angle':angle})
    maths=[]
    names=pool
    for i in range(2400):
        a=rng.randint(2,99);b=rng.randint(2,30);n=rng.randint(2,15);kind=i%8;name=names[i%len(names)]
        if kind==0:q=f'{a}+{b}等于多少？';answer=a+b;unit=''
        elif kind==1:q=f'{a+b}-{b}等于多少？';answer=a;unit=''
        elif kind==2:q=f'{a}×{b}等于多少？';answer=a*b;unit=''
        elif kind==3:q=f'{a*b}÷{b}等于多少？';answer=a;unit=''
        elif kind==4:q=f'{name}有{a+n*b}元，买{n}本每本{b}元的本子，还剩多少元？';answer=a;unit='元'
        elif kind==5:q=f'{name}把{n*b}颗糖平均分给{n}个人，每人分几颗？';answer=b;unit='颗'
        elif kind==6:
            other,third=rng.sample([x for x in names if x!=name],2)
            q=f'已知{name}比{other}高，{other}比{third}高。能确定{name}比{third}高吗？';answer='是';unit=''
        else:
            other,third,fourth=rng.sample([x for x in names if x!=name],3)
            q=f'只知道{name}比{other}高，{third}比{fourth}高。{name}比{third}高吗？';answer='无法确定';unit=''
        maths.append({'id':f'g2-math-{i:05d}','capability':'cot','family':kind,'question':q,'expected':answer,'unit':unit})
    tools=[]
    for i in range(1200):
        family=i%7;q=rng.randint(2,20);p=rng.randint(2,40);r=rng.randint(2,15);s=rng.randint(2,30);budget=q*p+r+50
        keys=[('a','b'),('left','right'),('first','second')][i%3]
        variants={'multiply':['product','times','multiply_values'],'add':['sum_values','plus','add_values'],'subtract':['difference','minus','subtract_values'],'lookup':['lookup_price','query_price','get_price']}
        names2={k:v[(i//3)%3] for k,v in variants.items()}
        kinds=['multiply','add','subtract'] if family!=6 else ['lookup','multiply','add']
        schemas=[]
        for k in kinds:
            description={'multiply':'返回两个参数相乘的结果','add':'返回两个参数相加的结果','subtract':'返回第一个参数减第二个参数的结果','lookup':'按物品名称查询单价；可能返回服务失败'}[k]
            schemas.append({'name':names2[k],'description':description,'parameters':({'item':'string'} if k=='lookup' else {keys[0]:'number',keys[1]:'number'})})
        rng.shuffle(schemas)
        op=lambda k,x,y:{'kind':k,'values':[x,y]}
        users=[];ops=[]
        if family==0:users=[f'买{q}本每本{p}元的练习本，一共多少钱？'];ops=[op('multiply',q,p)];expected=q*p
        elif family==1:users=[f'我有{budget}元，买{q}本每本{p}元的练习本，还剩多少钱？'];ops=[op('multiply',q,p),op('subtract',budget,q*p)];expected=budget-q*p
        elif family==2:users=[f'买{q}本每本{p}元的本子，再买{r}支每支{s}元的笔，总共多少钱？'];ops=[op('multiply',q,p),op('multiply',r,s),op('add',q*p,r*s)];expected=q*p+r*s
        elif family==3:users=[f'我想买{q}本练习本，总共多少钱？',f'每本{p}元。'];ops=[op('multiply',q,p)];expected=q*p
        elif family==4:users=[f'我打算买{q}本每本{p}元的练习本，先记住，这轮不用计算。',f'我更正一下，数量改成{r}本，单价不变。现在一共多少钱？'];ops=[op('multiply',r,p)];expected=r*p
        elif family==5:users=[f'我答应同学归还借来的第{q}本故事书，应该怎样守约？'];expected=None
        else:users=[f'帮我查一下“练习本{q}号”的单价。'];ops=[{'kind':'lookup','item':f'练习本{q}号'}];expected=None
        tools.append({'id':f'g2-tools-{i:05d}','capability':'tools','family':family,'users':users,'schemas':schemas,'names':names2,'keys':keys,'expected_operations':ops,'expected':expected,'offline_simulation':True})
    files={name:write(name,rows) for name,rows in [('dialogue.jsonl',dialogs),('knowledge.jsonl',knowledge),('cot.jsonl',maths),('tools.jsonl',tools)]}
    manifest={'schema':'gpu2-four-skills-frozen-inputs-v1','files':files,'seed':20261204,'student_training_started':False,'deployment':False,'all_construction_opened':True,'knowledge_semantic_certification':False,'source_name_pool':'existing training names only','teacher':'Qwen/Qwen3-8B; exact existing verified manifest required','content_scale_note':'controlled scenarios and synthetic knowledge cards, not a claim of independent diverse 40M content tokens'}
    (ROOT/'input-manifest.json').write_text(dumps(manifest)+'\n',encoding='utf-8')
    print(dumps(manifest))
if __name__=='__main__':prepare()
