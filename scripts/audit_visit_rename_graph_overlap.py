"""Measure which opened scenes share printed layouts or rooted, three-world structures with training."""
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path

from audit_small_query_triad import parse,signed
from audit_visit_rename_stream import OUT,SMALL,save,s0
from audit_triad_visit_rename import records,must


def signatures(rows):
    must(len(rows)==12,'expected a complete crossed scene')
    pair=[]
    for arm in ('base','augmented'):
        names={};material=[]
        by_world={}
        for row in (r for r in rows if r['representation']==arm):
            clauses,q,es,_,_,_=parse(row['question'])
            for l,r,comparison in (*clauses,q):
                for w in (l,r):
                    if w not in names:names[w]=len(names)
            material.append((row['world'],row['cell'],tuple((names[l],names[r],c) for l,r,c in (*clauses,q))))
            if row['cell']=='forward':
                by_world[row['world']]=(es,signed(q))
        anchors=by_world['positive'][1]
        must(all(q==anchors for es,q in by_world.values()),'changed world query roles')
        others=sorted(set(names)-set(anchors))
        minimum=None
        for order in permutations(others):
            remap={w:i for i,w in enumerate((*anchors,*order))}
            normalized=tuple(tuple(sorted((remap[u],remap[v]) for u,v in by_world[world][0]))
                             for world in ('positive','negative','unknown'))
            if minimum is None or normalized<minimum:
                minimum=normalized
        pair.append((tuple(material),minimum))
    must(pair[0][1]==pair[1][1],'two name views have different rooted structures')
    return (pair[0][0],pair[1][0]),pair[0][1]


def signatures_by_split(split):
    scenes=defaultdict(list)
    for row in records(SMALL/(split+'.jsonl')):
        scenes[row['scene']].append(row)
    return {key:(r[0]['stage'],r[0]['cohort'],*signatures(r)) for key,r in scenes.items()}


def overlap():
    train=signatures_by_split('train');opened=signatures_by_split('open')
    must(len(train)==360 and len(opened)==120 and not set(train)&set(opened),'wrong data or repeated IDs')
    counts=defaultdict(Counter)
    for _,(stage,cohort,printed,canon) in opened.items():
        refs=[r for r in train.values() if r[0]==stage]
        for key in (stage+'/'+cohort,stage,'all'):
            c=counts[key];c['open_scenes']+=1
            if any(r[2]==printed for r in refs):c['same_printed_layout_both_arms']+=1
            if any(r[3]==canon for r in refs):c['same_three_world_rooted_digraph']+=1
    effect={stage:{'training_distinct_canonical':len({r[3] for r in train.values() if r[0]==stage}),
                   'opened_distinct_canonical':len({r[3] for r in opened.values() if r[0]==stage})}
            for stage in ('direct','turn','rewire')}
    return {'schema':'triad-open-vs-train-underlying-structure-v1','source_sha256':{split:s0.sha(SMALL/(split+'.jsonl')) for split in ('train','open')},
            'canonical':'orient comparisons by semantics; fix the same ordered forward query endpoints across positive/negative/unknown; permute all remaining entities simultaneously, disregarding presentation order',
            'printed_layout':'canonicalize first-seen names separately per view; all twelve ordered dialogs preserve comparison words, fact order, operand order, direction and world',
            'stage_populations':effect,'opened_matching_some_training_scene':{k:dict(v) for k,v in sorted(counts.items())},'code_sha256':s0.sha(Path(__file__))}


if __name__=='__main__':
    dst=OUT/'underlying-structure-overlap.json'
    value=overlap();save(dst,value)
    print(dst,s0.sha(dst),value['opened_matching_some_training_scene']['all'],flush=True)
