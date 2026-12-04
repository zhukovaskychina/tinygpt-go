"""Deterministic proportional stock selection; no new generation or training."""
from collections import Counter,defaultdict
from datetime import datetime
import itertools,json,math,random,re
from pathlib import Path
from course_row_contract import canonical,digest,sha
from validate_rule_expansion import validate_row as rule_oracle
from state_oracle import validate_row as state_oracle

ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
PROFILES=REPO/'out/balanced-course-training-20261203/ten-pool-mechanical-source-inventory-v1'
BASE=REPO/'out/unified-course-contract-20261204-v1/export-with-natural'
SEED=20261204
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def rows(p):
    with Path(p).open(encoding='utf-8-sig') as f:
        for i,line in enumerate(f,1):yield i,json.loads(line)
def text(row):return '\n'.join(m['content'] for m in row['messages'])
def source(name):
    d=load(PROFILES/(name+'.profile.json'));p=Path(d['path']);p=p if p.is_absolute() else REPO/p
    if sha(p)!=d['sha256']:raise ValueError('profile/source SHA mismatch '+name)
    return p,d
def allocate(counts,n):
    total=sum(counts.values())
    if total<n:raise ValueError('not enough eligible stock')
    q={k:n*v//total for k,v in counts.items()}
    remainder=sorted(counts,key=lambda k:(-(n*counts[k]%total),str(k)))
    for k in remainder[:n-sum(q.values())]:q[k]+=1
    return q
def tv(a,b):
    na,nb=sum(a.values()),sum(b.values())
    return .5*sum(abs(a.get(k,0)/na-b.get(k,0)/nb) for k in set(a)|set(b))
def write_json(p,x):
    with p.open('x',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def annotate_answer(row,answer=None):
    final=row['messages'][-1]['content'];answer=str(row['answer']) if answer is None else answer
    if not answer or not final.endswith(answer):raise ValueError('source answer not at actual assistant end')
    row['answer_spans']=[{'message_index':len(row['messages'])-1,'start':len(final)-len(answer),'end':len(final)}]

class Select:
    def __init__(self):
        self.report={'started_at':now(),'status':'selecting','seed':SEED,'student_training_started':False,'deployment':False,'sources':{},'targets':{'math':180000,'reasoning':120000,'user_state':70000}}
        self.sources=[];self.seen=set();self.parents=set();self.blocked=set();self.excluded=Counter();self.group_reasons=defaultdict(set)
        held_path=REPO/'data/balanced-writing-v1/plan/forbidden_entities.json';self.held=load(held_path)
        if len(self.held)!=640:raise ValueError('held name pool drift')
        self.pattern=re.compile('|'.join(map(re.escape,self.held)));self.report['held_names_sha256']=sha(held_path)
        self.persona=load(REPO/'data/persona/rabbit.json')
        self.base_manifest=load(BASE/'manifest.json')
        self.out=ROOT/'selected';self.out.mkdir(exist_ok=False)
        self.audit=(ROOT/'excluded-rows.jsonl').open('x',encoding='utf-8')
    def descriptor(self,p,pool,origin='new',**kw):
        value={'path':str(p.resolve()),'sha256':sha(p),'pool':pool,'replay_class':origin,**kw};self.sources.append(value);return value
    def filter_base(self):
        # Close exclusions over source parents across essay/derived reading/session pairs.
        for name,item in self.base_manifest['files'].items():
            p=BASE/name
            if sha(p)!=item['sha256']:raise ValueError('base source changed')
            for line,r in rows(p):
                parent=r['source_document_id'];split=str(r.get('provenance',{}).get('source_split','')).lower()
                if any(k in split for k in ('opened-dev','sealed','holdout','construction-isolated')):
                    self.blocked.add(parent);self.group_reasons[parent].add('existing-dev-or-isolated-source')
                hit=self.pattern.search(text(r))
                if hit:self.blocked.add(parent);self.group_reasons[parent].add('held-name-in-visible-text')
        counts={}
        for name,item in self.base_manifest['files'].items():
            p=BASE/name;target=self.out/('base-'+name);n=0
            with target.open('x',encoding='utf-8') as f:
                for line,r in rows(p):
                    if r['source_document_id'] in self.blocked:
                        self.excluded['base-parent-exclusion']+=1;self.audit.write(canonical({'path':str(p),'line':line,'parent':r['source_document_id'],'reasons':sorted(self.group_reasons[r['source_document_id']])})+'\n');continue
                    key=digest(r['messages'])
                    if key in self.seen:raise ValueError('base duplicate not expected')
                    self.seen.add(key);self.parents.add(r['source_document_id']);f.write(canonical(r)+'\n');n+=1
            counts[name]=n;pool,origin=name.rsplit('.',2)[:2]
            self.descriptor(target,pool,origin)
        self.report['base_rows_retained']=counts;self.report['base_blocked_parent_count']=len(self.blocked)
        write_json(ROOT/'blocked-parent-groups.json',{k:sorted(v) for k,v in self.group_reasons.items()})
        print('base_filter_complete='+canonical({'retained':sum(counts.values()),'blocked_parents':len(self.blocked)}),flush=True)
    def eligible(self,r):
        parent=r.get('scene_id') or r.get('source_document_id') or r.get('document_id')
        if parent in self.parents or parent in self.blocked:return False
        if r.get('split')!='train':return False
        if self.pattern.search(text(r)):
            self.excluded['stock-held-name']+=1;return False
        if digest(r['messages']) in self.seen:return False
        return True
    def choose_indices(self,bins,n):
        counts={k:len(v) for k,v in bins.items()};quotas=allocate(counts,n);rng=random.Random(SEED)
        indices=set()
        for key in sorted(bins,key=str):indices.update(rng.sample(bins[key],quotas[key]))
        return indices,counts,quotas
    def math(self):
        path,profile=source('math-current600k');bins=defaultdict(list);full_categories=Counter();full_modes=Counter()
        for line,r in rows(path):
            full_categories[r['category']]+=1;full_modes[r['metadata']['format']]+=1
            if self.eligible(r):bins[(r['category'],r['metadata']['format'])].append(line)
        indices,counts,quotas=self.choose_indices(bins,180000);target=self.out/'stock-math.jsonl';actual=Counter();modes=Counter()
        with target.open('x',encoding='utf-8') as f:
            for line,r in rows(path):
                if line not in indices:continue
                rule_oracle(r);annotate_answer(r);key=digest(r['messages'])
                if key in self.seen:raise ValueError('math duplicate after selection')
                self.seen.add(key);self.parents.add(r['scene_id']);actual[r['category']]+=1;modes[r['metadata']['format']]+=1
                r['quality_status']='frozen programmatic source; independent actual-text oracle rechecked';r['metadata'].update(stock_source_sha256=profile['sha256'],stock_source_line=line)
                f.write(canonical(r)+'\n')
        self.descriptor(target,'math',terminal_answer_marker='答案：',terminal_answer_pools=['math'])
        # Comparisons/remainders have direct labels without an answer marker.
        self.sources[-1].pop('terminal_answer_marker');self.sources[-1].pop('terminal_answer_pools')
        self.report['sources']['math']={'source_sha256':profile['sha256'],'selected':len(indices),'categories':dict(actual),'modes':dict(modes),'category_tv_vs_full_train':tv(actual,full_categories),'mode_tv_vs_full_train':tv(modes,full_modes),'source_structure_alignment_scope':'original source audit retained; no sealed question text opened'}
        print('selected_math='+canonical(self.report['sources']['math']),flush=True)
    def reasoning(self):
        path,profile=source('reasoning-current600k');bins=defaultdict(list);full_categories=Counter();full_modes=Counter();eligible_groups=0
        def grouped():
            return itertools.groupby(rows(path),key=lambda item:item[1]['scene_id'])
        for scene,group in grouped():
            group=list(group)
            if len(group)!=3 or {r['answer'] for _,r in group}!={'是','否','无法确定'}:raise ValueError('reasoning group not complete three-state')
            first=group[0][1];full_categories[first['category']]+=3;full_modes[first['metadata']['format']]+=3
            if all(self.eligible(r) for _,r in group):bins[(first['category'],first['metadata']['format'])].append(group[0][0]);eligible_groups+=1
        indices,counts,quotas=self.choose_indices(bins,40000);target=self.out/'stock-reasoning.jsonl';actual=Counter();modes=Counter();labels=Counter();n=0
        with target.open('x',encoding='utf-8') as f:
            for scene,group in grouped():
                group=list(group)
                if group[0][0] not in indices:continue
                for line,r in group:
                    rule_oracle(r);annotate_answer(r);key=digest(r['messages'])
                    if key in self.seen:raise ValueError('reasoning duplicate after selection')
                    self.seen.add(key);actual[r['category']]+=1;modes[r['metadata']['format']]+=1;labels[r['answer']]+=1;n+=1
                    r['quality_status']='frozen programmatic source; independent closure/proof-edge oracle rechecked';r['metadata'].update(stock_source_sha256=profile['sha256'],stock_source_line=line,complete_three_state_group_selected=True)
                    f.write(canonical(r)+'\n')
                self.parents.add(scene)
        self.descriptor(target,'reasoning')
        self.report['sources']['reasoning']={'source_sha256':profile['sha256'],'selected':n,'complete_groups':len(indices),'labels':dict(labels),'categories':dict(actual),'modes':dict(modes),'category_tv_vs_full_train':tv(actual,full_categories),'mode_tv_vs_full_train':tv(modes,full_modes),'no_new_holdout_text_opened':True}
        print('selected_reasoning='+canonical(self.report['sources']['reasoning']),flush=True)
    def memory(self):
        path,profile=source('user-state-current-v4');bins=defaultdict(list)
        for line,r in rows(path):
            if self.eligible(r):bins[(r['category'],str(r['turn_bucket']))].append(line)
        indices,counts,quotas=self.choose_indices(bins,70000);target=self.out/'stock-user-state.jsonl';actual=Counter();turns=Counter()
        with target.open('x',encoding='utf-8') as f:
            for line,r in rows(path):
                if line not in indices:continue
                state_oracle(r,self.persona,check_encoding=False);key=digest(r['messages'])
                if key in self.seen:raise ValueError('memory duplicate after selection')
                self.seen.add(key);self.parents.add(r['scene_id']);actual[r['category']]+=1;turns[str(r['turn_bucket'])]+=1
                final=r['messages'][-1]['content'];end=len(final.rstrip('。.!！?？ \t'))
                r['answer_spans']=[{'message_index':len(r['messages'])-1,'start':0,'end':end}]
                r['quality_status']='programmatic state source; independent actual-history replay oracle rechecked';r['metadata']={'stock_source_sha256':profile['sha256'],'stock_source_line':line,'final_dependent_answer_aux':True,'not_ordinary_chat':True}
                f.write(canonical(r)+'\n')
        self.descriptor(target,'user_state');self.report['sources']['user_state']={'source_sha256':profile['sha256'],'selected':len(indices),'categories':dict(actual),'turn_buckets':dict(turns),'held640_checked':True}
        print('selected_memory='+canonical(self.report['sources']['user_state']),flush=True)
    def small_sources(self):
        for name,pool in [('knowledge-character-fields','knowledge'),('knowledge-science-known-current','knowledge'),('reading-current42','reading')]:
            path,profile=source(name);target=self.out/(name+'.jsonl');n=0
            with target.open('x',encoding='utf-8') as f:
                for line,r in rows(path):
                    parent=r.get('parent_document_id') or r.get('source_document_id') or r.get('document_id') or r.get('scene_id')
                    if parent in self.blocked or self.pattern.search(text(r)):continue
                    key=digest(r['messages'])
                    if key in self.seen:continue
                    self.seen.add(key);r['metadata']={**(r.get('metadata') or {}),'stock_source_sha256':profile['sha256'],'stock_source_line':line,'source_quality_not_promoted':True}
                    if pool=='knowledge':annotate_answer(r,r['messages'][-1]['content'])
                    if name=='knowledge-character-fields' and r.get('character'):r['source_document_id']='character:'+r['character']
                    f.write(canonical(r)+'\n');n+=1
            if n:self.descriptor(target,pool,quality_status=profile['oracle_identity'])
            self.report['sources'][name]={'source_sha256':profile['sha256'],'selected':n,'quality_scope':profile['oracle_identity']}
            print('selected_small='+name+' rows='+str(n),flush=True)
    def finish(self):
        self.audit.close()
        for cap in ('math','reasoning'):
            for key in ('category_tv_vs_full_train','mode_tv_vs_full_train'):
                if self.report['sources'][cap][key]>.05:raise ValueError('stock selection alignment drift >0.05')
        audit_path=REPO/'data/rule-expansion-v1/inventory-v2/validation.json';original=load(audit_path)
        if not original['alignment_pass'] or not original['rule_evidence_ready'] or original['shortcut_issues']:raise ValueError('original rule alignment/shortcut gate not passed')
        self.report.update(status='selection_complete_pending_uniform_export',finished_at=now(),exclusions=dict(self.excluded),original_rule_validation_sha256=sha(audit_path),original_rule_gates={'validation_pass':original['validation_pass'],'alignment_pass':original['alignment_pass'],'rule_evidence_ready':original['rule_evidence_ready']},full_joint_eval_alignment_not_yet_frozen=True)
        write_json(ROOT/'selection-report.json',self.report);write_json(ROOT/'sources.expanded.json',{'schema':'tinygpt-course-source-list-v1','sources':self.sources,'note':'budget addition candidates; quality labels retained; final formal gates remain closed'})
        print('selection_finished_at='+self.report['finished_at'],flush=True)
def main():
    task=Select()
    try:task.filter_base();task.math();task.reasoning();task.memory();task.small_sources();task.finish()
    finally:
        if not task.audit.closed:task.audit.close()
if __name__=='__main__':main()
