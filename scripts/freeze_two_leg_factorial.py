"""Freeze same-question two-edge counterfactuals, recover exact training exposure from the actual draw trace."""
from collections import Counter,defaultdict
from itertools import product
import json
from pathlib import Path

from audit_small_query_triad import parse,signed
from audit_triad_visit_rename import records,must
import audit_anchored_plus_graph_sampler as s
from audit_visit_rename_stream import save

ROOT=s.ROOT
OUT=ROOT/'out/two-leg-factorial-fixed-6000-cpu-20261202-v1'
FIXED=ROOT/'out/anchored-small-triad-training-audit-20261202-v1/step-6000'
SMALL=s.DATA/'small-query-triad-v1'
EQ=s.DATA/'small-query-equal-degree-v1'
MODEL='ab58997e4b00e3633c95c7601c896ebcc76b692098d65f887f8a24d2a30474e5'
CONDITIONS=('unchanged','near','far','both')


def text(clauses):return '。'.join(a+'比'+b+c for a,b,c in clauses)


def make_rows(path,split,learned):
    returned=[]
    grouped=defaultdict(dict)
    for r in records(path):
        if r['hops']==2 and r['world']=='positive':
            grouped[r['scene']][r['representation'],r['cell']]=r
    for scene,g in grouped.items():
        for rep in ('base','augmented'):
            src=g[rep,'forward'];f,q,e,n,gold,h=parse(src['question']);a,b=signed(q)
            mids=[m for m in n if (a,m) in e and (m,b) in e]
            must(len(mids)==1 and gold=='是' and h==2,'lost unique proof')
            mid=mids[0]
            slots=[next(i for i,clause in enumerate(f) if signed(clause)==edge) for edge in ((a,mid),(mid,b))]
            for state,cell in product(CONDITIONS,('forward','reverse')):
                row=g[rep,cell];_,qry,_,_,_,_=parse(row['question']);chosen={CONDITIONS[1]:[slots[0]],CONDITIONS[2]:[slots[1]],CONDITIONS[3]:slots}.get(state,[])
                cf=tuple((y,x,sign) if i in chosen else (x,y,sign) for i,(x,y,sign) in enumerate(f))
                prompt='请根据已知信息回答。'+text(cf)+'。'+text((qry,))+'吗？'
                ff,qq,ee,nn,label,dist=parse(prompt)
                target={'near':'无法确定','far':'无法确定','unchanged':'是' if cell=='forward' else '否','both':'否' if cell=='forward' else '是'}[state]
                must(ff==cf and qq==qry and nn==n and len(prompt)==len(row['question']) and label==target and
                     dist==(None if state in ('near','far') else 2),'invalid counterfactual')
                must(state!='unchanged' or prompt==row['question'],'unchanged cell is not byte-identical')
                item={**row,'id':scene+'/'+rep+'/'+state+'/'+cell,'condition':state,'subset':split,'question':prompt,'answer':target,
                    'layout':row.get('layout',row['stage']),'anchor_widths_equal':len(a)==len(mid)==len(b),'base_positive_source_id':row['id'],
                    'source_proof_slots_0based':slots,'middle':mid,'near_anchor':a,'far_anchor':b,
                    'source_native_all12':learned.get(scene),'messages':[{'role':'user','content':prompt},{'role':'assistant','content':'答案：'+target+'。'}]}
                returned.append(item)
    return returned


def diag_key(row):
    _,q,edges,_,_,_=parse(row['question'])
    return (tuple(sorted(edges)),signed(q))


def prepare():
    train_run=s.read(FIXED/'train/run.json')
    must(train_run['checkpoint_sha256']==MODEL and train_run['steps_done']==6000,'wrong terminal')
    rawbase=FIXED/'evaluations/step-6000/small-fit/attempt-1'
    must(s.sha(rawbase/'raw.jsonl')==s.read(rawbase/'summary.json')['raw_sha256'],'changed native fit scores')
    learned=defaultdict(list)
    for row in records(rawbase/'raw.jsonl'):learned[row['scene']].append(row['correct'])
    must(len(learned)==120 and all(len(v)==12 for v in learned.values()),'wrong native fit memberships')
    cases=make_rows(SMALL/'fit.jsonl','small-fit',{k:all(v) for k,v in learned.items()})+make_rows(EQ/'open.jsonl','equal-open',{})
    must(len(cases)==len({r['id'] for r in cases})==len({r['question'] for r in cases})==1920,'unexpected paired population')
    ids={r['question']:r for r in cases}
    graph_ref=defaultdict(list)
    for row in cases:graph_ref[diag_key(row)].append(row)
    source=s.inputs()|{'triad':SMALL/'train.jsonl'}
    order=[*s.OLD_ORDER,'graph','triad']
    trace=FIXED/'ordered-draws.bin'
    must(s.sha(trace)==train_run['draw_hashes']['all']=='7bdcf27e1ca02b9f359c60bd0cb9b5f0b4cb7a91adfa7778a16cf645edbbf031','wrong fixed-name draw trace')
    drawn=defaultdict(Counter)
    for k,i in s.PACK.iter_unpack(trace.read_bytes()):drawn[order[k]][i]+=1
    must(set(drawn)==set(source) and sum(sum(c.values()) for c in drawn.values())==864000,'bad actual draws')
    for row in cases:
        row.update(actual_exact_presentations=0,actual_exact_dialog_presentations=0,actual_equal_named_semantics_in_triad=0,source_memberships=[])
    hashes={}
    for key,path in source.items():
        hashes[key]=s.sha(path)
        for i,record in enumerate(records(path)):
            frequency=drawn[key].get(i,0);messages=record['messages']
            if not frequency:continue
            for q in {m['content'] for m in messages if m['role']=='user'}:
                if q in ids:
                    r=ids[q];r['actual_exact_presentations']+=frequency;r['source_memberships'].append([key,i,frequency])
                    if messages==r['messages']:r['actual_exact_dialog_presentations']+=frequency
            if key=='triad':
                for match in graph_ref.get(diag_key(record),()):
                    match['actual_equal_named_semantics_in_triad']+=frequency
    conditions={}
    for k in ('small-fit','equal-open'):
        for state in CONDITIONS:
            rows=[r for r in cases if r['subset']==k and r['condition']==state]
            conditions[k+'/'+state]={'n':len(rows),'actual_prompt_seen':sum(bool(r['actual_exact_presentations']) for r in rows),
                'actual_full_dialog_seen':sum(bool(r['actual_exact_dialog_presentations']) for r in rows),
                'same_named_digraph_and_query_seen':sum(bool(r['actual_equal_named_semantics_in_triad']) for r in rows)}
    OUT.mkdir(exist_ok=False)
    path=OUT/'cases.jsonl'
    with path.open('x',encoding='utf8',newline='\n') as f:
        for r in cases:f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
    save(OUT/'inputs-freeze.json',{'schema':'two-leg-factorial-v1','deployment':False,'model_sha256':MODEL,
        'training_raw_trace':s.sha(trace),'actual_consumed_source_sha256':hashes,'prompt_exposure_by_condition':conditions,
        'actual_exposure_scope':'all 864000 optimizer rows of the fixed-name 6000-step continuation',
        'formal_population':{'small-fit':80,'equal-open':40},'cases_sha256':s.sha(path),'native_fit_raw_sha256':s.sha(rawbase/'raw.jsonl'),
        'sources':{str(p.relative_to(ROOT)):s.sha(p) for p in (SMALL/'fit.jsonl',EQ/'open.jsonl')},'freezer_sha256':s.sha(Path(__file__))})
    print(s.sha(OUT/'inputs-freeze.json'),conditions,flush=True)


if __name__=='__main__':prepare()
