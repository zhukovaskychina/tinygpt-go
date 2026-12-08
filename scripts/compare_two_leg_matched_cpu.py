"""Regrade identical four-cell prompts and independently reconstruct each checkpoint's actual 1000-step exposure."""
from collections import Counter,defaultdict
import json
from pathlib import Path

import audit_anchored_plus_graph_sampler as s
from audit_small_query_triad import parse,signed
from audit_visit_rename_stream import save
from audit_triad_visit_rename import records,DATA,SMALL,must
from freeze_two_leg_factorial import OUT as INITIAL,diag_key
from score_two_leg_factorial import summarize,STATES,REPS,CELLS
from run_two_leg_matched_cpu import MODELS

OUT=s.OUT/'two-leg-factorial-matched1000-cpu-20261202-v1'


def training(cases,arm):
    root=OUT/arm
    snap=s.read(root/'snapshot-lock.json')
    source=root/'observed-prefix.bin'
    prior=s.read(s.OUT/'triad-visit-rename-independent-20261202-v1/sampler.json')['gates']['1000']
    h=s.sha(source)
    must(h==snap['actual_1000_draws_sha256']==prior['control_all' if arm=='fixed-1000' else 'all'],'wrong matched trace')
    order=[*s.OLD_ORDER,'graph','triad']
    used=defaultdict(Counter)
    for k,i in s.PACK.iter_unpack(source.read_bytes()):used[order[k]][i]+=1
    expected=s.inputs()|{'triad':(SMALL if arm=='fixed-1000' else DATA)/'train.jsonl'}
    must(set(used)==set(expected) and sum(sum(v.values()) for v in used.values())==144000,'wrong number of actual optimizer rows')
    exact={r['question']:r for r in cases};graph=defaultdict(list);counts=defaultdict(Counter)
    for r in cases:graph[diag_key(r)].append(r['id'])
    locks={}
    for k,p in expected.items():
        locks[k]=s.sha(p)
        for i,r in enumerate(records(p)):
            n=used[k].get(i)
            if not n:continue
            for q in {m['content'] for m in r['messages'] if m['role']=='user'}:
                if q in exact:
                    case=exact[q];counter=counts[case['id']];counter['exact_prompt']+=n
                    counter['exact_dialog']+=n*(r['messages']==case['messages'])
            if k=='triad':
                for id_ in graph.get(diag_key(r),()):
                    counts[id_]['same_named_triad_semantics']+=n
    grouping=defaultdict(Counter)
    for r in cases:
        c=grouping[r['subset']+'/'+r['condition']];c['n']+=1
        for metric in ('exact_prompt','exact_dialog','same_named_triad_semantics'):
            c[metric]+=bool(counts[r['id']][metric])
    return {'actual_ordered_draws_sha256':h,'source_sha256':locks,'cells':dict(grouping),'per_id':{k:dict(v) for k,v in counts.items() if +v}}


def paired(rows_a,rows_b,selected):
    counts=defaultdict(Counter)
    def change(metric,x,y):
        counts[metric]['both']+=x and y;counts[metric]['gained']+=y and not x
        counts[metric]['lost']+=x and not y;counts[metric]['neither']+=not x and not y
    scenes=defaultdict(dict)
    for a,b in zip(rows_a,rows_b,strict=True):
        if a['subset']!=selected:continue
        must((a['id'],a['question'],a['answer'])==(b['id'],b['question'],b['answer']),'different prompts')
        change('row/'+a['condition'],a['correct'],b['correct'])
        scenes[a['scene']][a['representation'],a['cell'],a['condition']]=(a['correct'],b['correct'])
    for g in scenes.values():
        for rep in REPS:
            for c in CELLS:
                for label,states in (('single_both',STATES[:3]),('all4',STATES)):
                    x,y=zip(*(g[rep,c,w] for w in states),strict=True)
                    change(label,all(x),all(y))
        x,y=zip(*g.values(),strict=True);change('all16',all(x),all(y))
    return dict(counts)


def audit():
    cases=list(records(INITIAL/'cases.jsonl'));tags=set();models={};rr=[]
    for arm,(_,sha) in MODELS.items():
        p=OUT/arm/'results';lock=s.read(p/'inputs.json');d=s.read(p/'summary.json')
        must(lock['model_sha256']==sha and lock['cases_sha256']==s.sha(INITIAL/'cases.jsonl') and lock['nice']==12 and
             lock['device']=='cpu' and lock['threads']==4 and lock['CUDA_VISIBLE_DEVICES']=='','wrong CPU evaluation inputs')
        rows=list(records(p/'raw.jsonl'));must(s.sha(p/'raw.jsonl')==d['raw_sha256'] and len(rows)==len(cases)==1920,'raw incomplete')
        for r,src in zip(rows,cases,strict=True):
            must(all(r[k]==src[k] for k in ('id','question','answer','condition','representation','subset','source_native_all12','anchor_widths_equal')),'changed frozen case')
        must(d['panels']==summarize(rows),'summary disagrees with raw')
        exposure=training(cases,arm);save(OUT/(arm+'-actual-exposure.json'),exposure)
        models[arm]={'checkpoint_sha256':sha,'started_at':d['started_at'],'finished_at':d['finished_at'],'raw_sha256':d['raw_sha256'],
            'summary_sha256':s.sha(p/'summary.json'),'actual_exposure_sha256':s.sha(OUT/(arm+'-actual-exposure.json')),
            'actual_1000_exposure':exposure['cells'],'panels':d['panels']};rr.append(rows)
    res={'schema':'two-leg-factorial-fixed-vs-rename-1000-v1','cases_sha256':s.sha(INITIAL/'cases.jsonl'),'deployment':False,
        'per_row_exposure_stratum_in_native_raw':'fixed 6000 reference; model-specific actual exposure in the linked receipts',
        'models':models,'gained_lost':{tag:paired(*rr,tag) for tag in ('small-fit','equal-open')},
        'verifier_sha256':s.sha(Path(__file__))}
    save(OUT/'matched-report.json',res)
    print(s.sha(OUT/'matched-report.json'),flush=True)


if __name__=='__main__':audit()
