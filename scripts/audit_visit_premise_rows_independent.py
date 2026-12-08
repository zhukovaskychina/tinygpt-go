"""Independently locate the two proof edges in the rendered second scene of every optimizer step."""
from collections import Counter,defaultdict
import hashlib
from itertools import islice
from pathlib import Path
import struct

from audit_small_query_triad import parse,signed
from audit_triad_visit_rename import DATA,records,must
from audit_visit_rename_stream import OUT,save,s0

SRC=DATA.with_name('small-query-visit-premises-v1')
ROLES=('first-descending','first-ascending','second-descending','second-ascending')


def inspect():
    mf=s0.read(SRC/'manifest.json')
    for k in ('train.jsonl','updates.jsonl'):
        must(s0.sha(SRC/k)==mf['files'][k]['sha256'],'changed premise source')
    must(s0.sha(DATA/'train.jsonl')==mf['source_sha256'] and s0.sha(DATA/'visits.jsonl')==mf['source_visits_sha256'],'wrong physical targets')
    schedule=iter(records(SRC/'updates.jsonl'));training=iter(records(DATA/'train.jsonl'));aux=iter(records(SRC/'train.jsonl'))
    source_visits=iter(records(DATA/'visits.jsonl'))
    qset=set();ids=set();classes=Counter();strata=defaultdict(Counter);vis=defaultdict(Counter);source_order=hashlib.sha256();aux_order=hashlib.sha256()
    source_questions=set();witnesses=Counter()
    for step in range(1,6001):
        main=list(islice(training,24));original_vis=list(islice(source_visits,2));v=next(schedule)
        must(len(main)==24 and original_vis[0]['stage']=='direct' and original_vis[1]['stage']==('turn' if step%2 else 'rewire'),'wrong pair of scenes')
        source_questions.update(r['question'] for r in main)
        split=[r for r in main[12:] if (r['world'],r['representation'])==(v['world'],v['representation'])]
        must(v['step']==step and v['world'] in ('positive','negative') and len(split)==2 and split[0]['cell']=='forward' and split[1]['cell']=='reverse','source conclusion missing')
        v0=original_vis[1];must(v0['step']==step and v['source_first_0based']==24*step-12==v0['first_row_0based'] and v['first_aux_row_0based']==4*(step-1),'physical start index mismatch')
        must(v['base_scene']==v0['scene'] and v['visit']==v0['visit'] and v['scene']==v0['visit_scene'],'wrong base scene')
        left,right=split;fidx=main.index(left)+24*(step-1);ridx=main.index(right)+24*(step-1)
        must((v['source_forward_row_0based'],v['source_reverse_row_0based'])==(fidx,ridx),'source index points at wrong row')
        a,q,e,n,g,h=parse(left['question']);a2,qr,e2,_,g2,h2=parse(right['question'])
        must(h==h2==2 and a==a2 and e==e2 and qr==(q[1],q[0],q[2]) and {g,g2}=={'是','否'},'actual pair not opposites')
        u,t=signed(q)
        if g=='否':u,t=t,u
        shared=[m for m in n if (u,m) in e and (m,t) in e]
        must(len(shared)==1,'two-hop witness absent or ambiguous')
        m=shared[0]
        candidates=dict(zip(ROLES,((u,m),(m,u),(m,t),(t,m))))
        found={}
        for j in range(4):
            r=next(aux);i=(step-1)*4+j
            must(r['id'] not in ids and r['question'] not in qset,'identical auxiliary query or ID repeated')
            must((r['aux_row_0based'],r['step'],r['source_forward_row_0based'],r['source_reverse_row_0based'])==(i,step,fidx,ridx)
                 and (r['source_forward_id'],r['source_reverse_id'])==(left['id'],right['id']),'auxiliary physical pointers disagree')
            must(all(r[k]==v[k] for k in ('base_scene','scene','visit','stage','layout','world','representation')),'wrong auxiliary stratum')
            facts,qq,es,ns,correct,dist=parse(r['question']);role=r['role']
            must(role in candidates and role not in found and qq==(*candidates[role],q[2]) and
                 facts==a and e==es and ns==n and r['midpoint']==m and dist==1,'auxiliary queried edge does not follow source evidence')
            must(r['question'].rsplit('。',1)[0]==left['question'].rsplit('。',1)[0] and r['answer']==correct and
                 r['messages']==[{'role':'user','content':r['question']},{'role':'assistant','content':'答案：'+correct+'。'}],'body or target differs')
            qset.add(r['question']);ids.add(r['id']);classes[correct]+=1;found[role]=correct
            source_order.update(struct.pack('<III',fidx,ridx,i));aux_order.update(struct.pack('<I',i))
        must(list(found)==v['roles'] and len(set(found.values()))==2 and Counter(found.values())=={'是':2,'否':2},'unbalanced actual step')
        k=v['representation']+'/'+v['world'];strata[v['layout']][k]+=1;vis[v['base_scene']][k]+=1;witnesses[len(n)]+=1
        if str(step) in mf['gates']:
            gate=mf['gates'][str(step)]
            must(source_order.hexdigest()==gate['ordered_source_and_aux_indices_sha256'] and aux_order.hexdigest()==gate['aux_index_sha256'] and
                 classes==gate['labels'],'prefix digest or class totals differ')
    must(all(next(it,None) is None for it in (schedule,training,source_visits,aux)),'extra input rows')
    must(len(ids)==24000 and len(vis)==240 and all(sorted(x.values())==[6,6,6,7] for x in vis.values()) and
         all(len(x)==4 and len(set(x.values()))==1 for x in strata.values()),'imbalanced base-scene stratification')
    must(not source_questions&qset,'auxiliary query repeats an actual primary 144k graph row')
    return {'schema':'independent-premise-24k-proof-v1','status':'pass','source_manifest_sha256':s0.sha(SRC/'manifest.json'),
        'training_sha256':s0.sha(SRC/'train.jsonl'),'updates_sha256':s0.sha(SRC/'updates.jsonl'),'actual_registry':mf['source_sha256'],
        'code_sha256':s0.sha(Path(__file__)),'steps':6000,'complete_double_edges':6000,'rows':len(ids),'unique_source_scenes':len(vis),
        'repeated_ids_or_questions':0,'shared_questions_with_main_graph':0,'shortest_directed_witness_ambiguous':0,
        'by_scene_size':dict(witnesses),'labels':dict(classes),'strata':dict(strata),'ordered_source_and_aux_indices_sha256':source_order.hexdigest()}


if __name__=='__main__':
    p=OUT/'premises-24k-check.json';r=inspect();save(p,r);print(s0.sha(p),r['strata'],flush=True)
