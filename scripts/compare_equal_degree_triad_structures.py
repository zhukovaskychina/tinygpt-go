"""Compare equal-degree public three-world structures to the 360 physically trained small triads."""
from collections import Counter,defaultdict
from pathlib import Path

from audit_visit_rename_graph_overlap import signatures
from audit_triad_visit_rename import records,must
from audit_visit_rename_stream import SMALL,OUT,s0,save

EQUAL=SMALL.with_name('small-query-equal-degree-v1')


def by_scene(path):
    scenes=defaultdict(list)
    for r in records(path):
        scenes[r['scene']].append(r)
    result=[]
    for sid,rows in scenes.items():
        literal,canonical=signatures(rows)
        result.append((sid,rows[0]['hops'],rows[0]['cohort'],literal,canonical))
    return result


def main():
    files=[SMALL/'train.jsonl',EQUAL/'train.jsonl',EQUAL/'open.jsonl']
    for p in files:
        must(s0.sha(p)==s0.read(p.with_name('manifest.json'))['files'][p.name]['sha256'],'file drift '+str(p))
    small,eq_train,opened=map(by_scene,files)
    must(tuple(map(len,(small,eq_train,opened)))==(360,240,80),'scene population drift')
    stats={}
    for hop in (1,2):
        cohort=[r for r in opened if r[1]==hop]
        base={r[4] for r in small};same_hop={r[4] for r in small if r[1]==hop}
        printed={r[3] for r in small};types={r[4] for r in cohort}
        native={r[4] for r in eq_train if r[1]==hop}
        def counts(group):
            return {'scenes':len(group),'small_any_hop_same_triple':sum(r[4] in base for r in group),
                    'small_same_hop_same_triple':sum(r[4] in same_hop for r in group),
                    'small_identical_printed_layout':sum(r[3] in printed for r in group),
                    'equal_degree_train_same_triple':sum(r[4] in native for r in group)}
        stats[str(hop)]={'all':counts(cohort),'by_names':{k:counts([r for r in cohort if r[2]==k]) for k in sorted({r[2] for r in cohort})},
                         'small_same_hop_scene_count':sum(r[1]==hop for r in small),'small_same_hop_distinct_triples':len(same_hop),
                         'equal_degree_open_distinct_triples':len(types),'equal_degree_train_distinct_triples':len(native),
                         'canonical_type_overlap_all_small':len(types&base),'canonical_type_overlap_equal_degree_train':len(types&native)}
    receipt={'schema':'equal-degree-open-relative-to-small-triad-360-v1','deployment':False,
             'method':'orient each printed edge by semantics, fix the two ordered forward-query roles, simultaneously permute all remaining nodes across positive,negative,unknown; exact canonical equality',
             'scope':'structures new relative to small triad-only source; same-name and renamed views must give the same rooted triple',
             'input_sha256':{p.relative_to(s0.ROOT).as_posix():s0.sha(p) for p in files},
             'reference_geometry_code_sha256':s0.sha(Path(__file__).with_name('audit_visit_rename_graph_overlap.py')),
             'script_sha256':s0.sha(Path(__file__)),'small_any_hop_distinct_triples':len({r[4] for r in small}),'depths':stats}
    path=OUT/'equal-degree-relative-to-small-source.json';save(path,receipt)
    print(path,s0.sha(path),stats,flush=True)


if __name__=='__main__':main()
