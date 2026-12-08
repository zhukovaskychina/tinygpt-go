"""Count literal public dev-name exposure in the exact previously observed S120 replay draws."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib
import json
import struct

from audit_held_name_exposure import NameMatcher
from audit_small_query_triad import parse
from audit_visit_rename_stream import s0,save
from prepare_diverse_dag_visit_course import OUT,DEST,ACTUAL
from diverse_dag_training_input import COURSE_SHA,check

RELEASE=s0.OUT/'diverse-dag-visits-training-input-20261202-v1'


def main():
    check(s0.sha(OUT/'manifest.json')==COURSE_SHA,'course changed')
    registration=s0.read(OUT/'manifest.json'); panels=s0.read(OUT/'dev-membership.json')
    rows_by_name=defaultdict(Counter)
    original=(ACTUAL/'ordered-draws.bin').read_bytes();teachers=(ACTUAL/'teachers.bin').read_bytes()
    check(hashlib.sha256(original).hexdigest()==registration['actual_control_draw_sha256'] and
          hashlib.sha256(teachers).hexdigest()==registration['actual_teacher_routes_sha256'],'actual control trace drift')
    old=bytearray()
    for i in range(6000):
        stream=original[i*720:i*720+600];old.extend(stream)
        for n,idx in struct.iter_unpack('<BI',stream):rows_by_name[s0.OLD_ORDER[n]][idx]+=1
    proof=s0.read(OUT/'sampler.json')['gates']['6000']
    check(hashlib.sha256(old).hexdigest()==proof['old'] and hashlib.sha256(teachers).hexdigest()==proof['teachers'],
          'original 720,000 draws or teacher routing changed')
    dev=defaultdict(set)
    with (DEST/'dev.jsonl').open('rb') as f:
        for r in map(json.loads,f):dev[r['scene']].update(parse(r['question'])[3])
    matcher=NameMatcher(sorted(set.union(*dev.values())));names=set();exposure={}
    for key,p in s0.inputs().items():
        check(s0.sha(p)==registration['original_replay_sources'][key], 'historical source SHA differs: '+key)
        counts=rows_by_name[key];found=set();n_rows=n_draws=verified=0
        with p.open('rb') as f:
            for i,buf in enumerate(f):
                if i not in counts:continue
                row=json.loads(buf);hits={n for m in row['messages'] for n in matcher.hits(m['content'])}
                verified+=1
                if hits:
                    found.update(hits);n_rows+=1;n_draws+=counts[i]
        check(verified==len(counts),'missing real old row')
        names.update(found);exposure[key]=dict(distinct_source_rows=len(counts),draws=sum(counts.values()),
            distinct_rows_with_literal_dev_name=n_rows,presentations_with_literal_dev_name=n_draws,names=sorted(found))
    direct=set(panels['actual_complete_names_in_unchanged_direct'])
    membership={}
    for sc,words in dev.items():
        x=panels['scenes'][sc]
        check((words&direct)==set(x['old_direct_exposed_names']),'direct membership mismatch')
        membership[sc]=dict(family=x['family'],local_seen=x['local_seen'],direct_hits=sorted(words&direct),replay_hits=sorted(words&names),
                            direct_clean=not words&direct,replay_clean=not words&names,all_planned_inputs_clean=not words&(names|direct))
    RELEASE.mkdir(exist_ok=False)
    (RELEASE/'replay-120.bin').write_bytes(old);(RELEASE/'teachers-144.bin').write_bytes(teachers)
    p=RELEASE/'replay-name-exposure.json'
    save(p,dict(planned_draws=720000,source=exposure,actual_control_draw_sha256=registration['actual_control_draw_sha256'],
           direct_unique_names=len(direct),replay_unique_names=len(names),all_planned_streams_unique_names=len(names|direct),
           initial_weight_training_exposure='not inventoried; the 906 strings are all historical training-lexicon entities',
           previously_fixed_direct_and_new_DAG_name_audit_sha256=s0.sha(OUT/'dev-membership.json'),scenes=membership))
    print(s0.sha(p),sum(r['all_planned_inputs_clean'] for r in membership.values()),flush=True)


if __name__=='__main__':main()
