"""Frozen, group-disjoint finite source components; no student training."""
import collections,json,math,sqlite3,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from course_row_contract import canonical,digest,sha,convert,checked_messages
from course_quality_rules import analyze
from course_content_budget import ContentAudit,student_budget
from train_comprehensive_course import budget_plan,POOL_MEAN_MODE,FiniteQueue
import train_source_components as adapter
from validate_rule_expansion import text_math,text_reasoning

CAPS=['essay','dialogue','user_state','reading','knowledge','poetry','math','reasoning','tools','cot']
BASE={'essay':.2,'dialogue':.12,'user_state':.1,'reading':.12,'knowledge':.12,'poetry':.06,'math':.12,'reasoning':.08,'tools':.04,'cot':.04}
OLD={'math','reasoning','dialogue','essay','tools','cot'}
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p):
    with Path(p).open(encoding='utf-8-sig') as f:
        for i,line in enumerate(f,1):
            if line.strip():yield i,json.loads(line)
def contexts(row):
    m=row['messages'];return [digest(m[:i]) for i in range(1,len(m),2)]
def title(row):
    import re
    match=re.search('《([^》]+)》',row['messages'][0]['content'])
    return match[1] if row['capability']=='essay' and match else None

class Groups:
    def __init__(self):self.parent=[];self.size=[];self.keys={}
    def add(self):
        i=len(self.parent);self.parent.append(i);self.size.append(1);return i
    def find(self,i):
        while self.parent[i]!=i:self.parent[i]=self.parent[self.parent[i]];i=self.parent[i]
        return i
    def link(self,i,key):
        if key not in self.keys:self.keys[key]=i;return
        a,b=self.find(i),self.find(self.keys[key])
        if a!=b:
            if self.size[a]<self.size[b]:a,b=b,a
            self.parent[b]=a;self.size[a]+=self.size[b]

def main():
    stage=ROOT/'package';stage.mkdir(exist_ok=False);db=sqlite3.connect(stage/'construction.sqlite')
    db.execute('pragma journal_mode=off');db.execute('pragma synchronous=off');db.execute('create table rows(i integer primary key, sig text unique, cap text, origin text, payload text)')
    registry={};sources=[];g=Groups();counters=collections.Counter();guard=set();guard_titles=set()
    for path in (ROOT/'evaluation/retention').glob('*.generalization.jsonl'):
        for _,row in rows(path):
            row={**row,'capability':path.name.split('.')[0]};guard.update(contexts(row));t=title(row)
            if t:guard_titles.add(t)
    source=REPO/'out/knowledge-20pct-stop-20261204-v1/export-v2';manifest=load(source/'manifest.json')
    if sha(source/'manifest.json')!='bb94a406708c81cdef7f9895b48045c41cb99d0b8feba010d547c3da88ccb5b1':raise ValueError('selected candidate changed')
    inv=REPO/'out/balanced-course-training-20261203/ten-pool-mechanical-source-inventory-v1'
    replay=[('math',inv/'legacy-source-views/math.oracle-normalized.candidate.jsonl','2d64ee3adbdf0223151889761faeaee28c1d4e96ee0903e91778604535a0fb1f'),
            ('reasoning',inv/'legacy-source-views/reasoning.oracle-normalized.candidate.jsonl','e86b2cfe5892dc1d8abac167ec80c1c0470288e9a58a9d7f603d62c7ef76261b'),
            ('dialogue',inv/'mechanical-source-views/legacy-ordinary-dialogue.jsonl','800cc5eff1d4ef6a9b01ca674aaccb9f428b931d75ca81b1c2befdf2d5236f89'),
            ('tools',inv/'mechanical-source-views/tools-legacy-origin.jsonl','f3ea2fcd00a06ff293e007d12e5c8fcae0f3a1e67197e075f0c84ef86939fa04')]
    def insert(row,path,source_sha,line_no,original):
        checked_messages(row['messages']);cs=contexts(row)
        if guard.intersection(cs) or title(row) in guard_titles:
            counters['opened_retention_context_or_title_excluded']+=1;return
        signature=digest(row['messages'])
        if db.execute('select 1 from rows where sig=?',(signature,)).fetchone():counters['duplicate_visible_row_removed']+=1;return
        i=g.add();cap=row['capability'];origin=row['source_origin_class']
        if origin not in ('old','new'):raise ValueError('unknown replay origin')
        row['package_source']={'path':str(path.resolve()),'sha256':source_sha,'line':line_no,'original_row_sha256':digest(original)}
        registry.setdefault(source_sha,{'path':str(path.resolve()),'paths':[str(path.resolve())],'replay_class':origin})
        if registry[source_sha]['replay_class']!=origin:raise ValueError('one source SHA has conflicting origin')
        # Keys are conservative mechanical identities, not independent fact proof.
        g.link(i,'parent:'+row['source_document_id']);g.link(i,'fact:'+row['fact_id'])
        for value in cs:g.link(i,'context:'+value)
        t=title(row)
        if t:g.link(i,'essay-title:'+t)
        if cap=='math':
            try:g.link(i,'parsed-arithmetic:'+text_math(row['messages'][0]['content'])['fact'])
            except (ValueError,SyntaxError,ZeroDivisionError):counters['math_fact_parser_unsupported']+=1
        db.execute('insert into rows values(?,?,?,?,?)',(i,signature,cap,origin,canonical(row)));counters['admitted:'+cap+'.'+origin]+=1
    for cap,path,expected in replay:
        if sha(path)!=expected:raise ValueError('legacy snapshot SHA drift '+str(path))
        sources.append({'path':str(path),'sha256':expected,'capability':cap,'replay_class':'old','init_seen_claim':False})
        descriptor={'path':str(path),'sha256':expected,'pool':cap,'replay_class':'old','origin_field':'_frozen_legacy_origin'}
        for line_no,original in rows(path):
            if cap=='math' and int(digest(original['messages'])[:12],16)%10!=0:continue
            raw=dict(original);raw['source_document_id']=raw.get('source_document_id') or raw.get('scene_group') or raw.get('group') or ('legacy-row:'+digest(raw['messages']))
            raw['metadata']={**raw.get('metadata',{}),'legacy_origin_basis':'previous frozen legacy source inventory; not per-row initialization exposure certification','historical_origin_evidence':raw.get('mechanical_derivation') or raw.get('mechanical_origin_binding')}
            row,_=convert(raw,descriptor,line_no);result=analyze(row)
            if result['quarantine']:counters['replay_quarantined']+=1;continue
            row=result['row']
            if cap in ('math','reasoning') and '答案：' in row['messages'][-1]['content']:
                text=row['messages'][-1]['content'];start=text.rfind('答案：')+3;end=len(text.rstrip('。.!！?？ '))
                if start<end:row['answer_spans']=[{'message_index':len(row['messages'])-1,'start':start,'end':end}]
            insert(row,path,expected,line_no,original)
        db.commit();print('legacy_loaded='+cap+' rows='+str(sum(v for k,v in counters.items() if k.startswith('admitted:'))),flush=True)
    # Preserve old provenance when a semantically identical current row exists.
    for name,item in sorted(manifest['files'].items(),key=lambda x:('.old.' not in x[0],x[0])):
        path=source/name
        if sha(path)!=item['sha256']:raise ValueError('candidate source drift')
        sources.append({'path':str(path),'sha256':item['sha256'],'rows':item['rows']})
        for line_no,row in rows(path):
            insert(row,path,item['sha256'],line_no,row)
            if line_no%50000==0:db.commit();print('loaded='+name+' line='+str(line_no),flush=True)
        db.commit()
    group_counts=collections.defaultdict(collections.Counter)
    for i,cap in db.execute('select i,cap from rows'):group_counts[g.find(i)][cap]+=1
    assignment={}
    for root in group_counts:
        cell=int(digest(['group-v1',20261204,root])[:12],16)%100
        assignment[root]='sealed' if cell>=98 else 'opened-dev' if cell>=96 else 'train'
    held_counts={s:collections.Counter() for s in ('opened-dev','sealed')}
    for root,kind in assignment.items():
        if kind!='train':held_counts[kind].update(group_counts[root])
    for kind in ('opened-dev','sealed'):
        for cap in CAPS:
            if held_counts[kind][cap]>=100:continue
            possible=sorted((root for root,count in group_counts.items() if count[cap] and assignment[root]=='train'),key=lambda x:digest([kind,cap,x]))
            for root in possible:
                if sum(group_counts[root].values())>2000:continue
                assignment[root]=kind;held_counts[kind].update(group_counts[root])
                if held_counts[kind][cap]>=100:break
            if held_counts[kind][cap]<100:raise ValueError('not enough disjoint held rows for '+kind+cap)
    for folder in ('train','opened-dev','sealed'):(stage/folder).mkdir()
    handles={};counts=collections.Counter();audit=ContentAudit();splitcaps=collections.defaultdict(collections.Counter);vocab=set(json.loads((ROOT/'reference/vocabulary.json').read_text(encoding='utf-8')))
    with (stage/'group-assignment.jsonl').open('x',encoding='utf-8') as ledger:
        for root,kind in assignment.items():ledger.write(canonical({'group':root,'split':kind,'rows':dict(group_counts[root])})+'\n')
    try:
        for i,cap,origin,payload in db.execute('select i,cap,origin,payload from rows order by i'):
            kind=assignment[g.find(i)];row=json.loads(payload);row['split']=kind;row['metadata']['frozen_group_id']='group:'+str(g.find(i));row['training_ready']=False;key=cap+'.'+origin
            relative=kind+'/'+(key if kind=='train' else cap)+'.jsonl'
            if relative not in handles:handles[relative]=(stage/relative).open('x',encoding='utf-8')
            handles[relative].write(canonical(row)+'\n');splitcaps[kind][cap]+=1
            if kind=='train':
                counts[key]+=1;audit.add(row)
                for m in row['messages']:
                    if set(m['content'])-vocab:raise ValueError('current frozen vocabulary does not cover replay; new migration required')
    finally:
        for f in handles.values():f.close()
    if any(c+'.old' not in counts for c in OLD):raise ValueError('old capability missing')
    weights={c+'.old':.4/6 for c in sorted(OLD)};weights['knowledge.new']=.12
    other=[k for k in counts if k.endswith('.new') and k!='knowledge.new'];denom=sum(BASE[k.rsplit('.',1)[0]] for k in other)
    weights.update({k:.48*BASE[k.rsplit('.',1)[0]]/denom for k in other})
    pools={k:{'path':'train/'+k+'.jsonl','rows':n,'sha256':sha(stage/'train'/(k+'.jsonl')),'capability':k.rsplit('.',1)[0],'replay_class':k.rsplit('.',1)[1]} for k,n in counts.items()}
    config={'schema':'balanced-course-package-v2','curriculum_layout':'source-components-v1','training_mode':POOL_MEAN_MODE,'pools':pools,'component_weights':weights,'source_registry':registry,'content_characters':audit.report()['content_characters'],'semantic_content_characters':audit.report()['semantic_content_characters'],'gate_semantic_content_characters':audit.report()['gate_semantic_content_characters'],'gates_passed':False,'deployment':False,'replay_ratio':.4,'replay_ratio_unit':'fixed per-update objective coefficient mass; raw row/visit shares reported separately','excluded_categories':[]}
    adapter.configure(config);steps=min(512,min(counts.values()));plan=budget_plan(dict(counts),None,steps,POOL_MEAN_MODE)
    config['plan']=plan
    if not 1<=min(v['epochs'] for v in plan['pools'].values())<=max(v['epochs'] for v in plan['pools'].values())<=2:raise ValueError('exposure budget')
    budget=student_budget({'dim':384,'layers':9,'heads':12,'context':2048,'vocab_size':len(vocab)+2,'gelu':True})
    if audit.report()['gate_semantic_content_characters']<budget['minimum_semantic_content_characters']:raise ValueError('post split content below actual 20M budget')
    config['student_budget']=budget
    (stage/'manifest.json').write_text(json.dumps(config,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    report={'source_rows_and_exclusions':dict(counters),'sources':sources,'splits':{k:dict(v) for k,v in splitcaps.items()},'train_components':dict(counts),'train_content_budget':audit.report(),'plan':plan,'old_objective_mass':sum(v for k,v in weights.items() if k.endswith('.old')),'raw_selected_old_row_share':sum(v for k,v in counts.items() if k.endswith('.old'))/sum(counts.values()),'group_count':len(group_counts),'cross_split_group_overlap':0,'retention_context_guard_count':len(guard),'semantic_scope':'Declared source/fact/visible context groups, titles and supported normalized arithmetic. Not full paraphrase independence or per-row legacy initialization exposure proof. Internal holdouts are constructed from opened source data, not a new blind study. Name-isolated rule panels are audited separately.','deployment':False,'student_training_started':False}
    (ROOT/'reports/package.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical({k:report[k] for k in ['splits','train_components','raw_selected_old_row_share','old_objective_mass']}),flush=True)
if __name__=='__main__':main()
