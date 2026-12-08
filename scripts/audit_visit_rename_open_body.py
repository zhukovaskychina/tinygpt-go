"""Search actual opened dialogs, source name views, and documented earlier public probes for visit aliases."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re

from audit_held_name_exposure import NameMatcher
from audit_multihop_answer import parse_question
from audit_visit_rename_stream import OUT,ROOT,save,s0
from audit_triad_visit_rename import DATA,parts,records,must

DIAG=ROOT/'data/reasoning-diagnostics'
BASE_POLICY=ROOT/'out/small-triad-visit-rename-release-20261202-v1/name-policy'
HAN=re.compile(r'[\u3400-\u9fff]+')
PAIR=re.compile(r'([\u3400-\u9fff]{1,4})比([\u3400-\u9fff]{1,4})[大小](?:吗)?')
CANDIDATE_SHA='072e9d7d7476bc8c4d90c628eaf21c0a74838ae6a79d1ef56ca7c333c88dea1d'
SUPPLEMENT={
    'answer-only-seen-pair-v1':('cases*.jsonl',), 'answer-only-values-v2':('*.direct.jsonl',),
    'entity-permutation-transfer-v1':('*holdout*.jsonl',),'mixed-name-views-v1':('*holdout*.jsonl',),
    'info-transfer-v1':('dev*.jsonl','test*.jsonl'),'real-entity-information-v1':('holdout*.jsonl',),
    'rename-consistency-ab-v1':('*.direct.jsonl',),'same-scene-sampling-newnames-v1':('holdout*.jsonl',),
    'rule-pool-probe-v1':('dev.jsonl','holdout*.jsonl'),'rule-probe-cross-v1':('test*.jsonl',),
    'rule-chain-probe-v1':('extrap.jsonl','holdout*.jsonl'),'rule-megapool-probe-v1':('holdout*.jsonl',),
    'rule-probe-v1':('dev.jsonl','holdout*.jsonl'),'rule-composition-v1':('*.test.jsonl',),
    'rule-multihop-v1':('probe.holdout*.jsonl',),'rule-multihop-v2':('probe.holdout*.jsonl',),
    'name-pool-scaling-v2':('*holdout*.jsonl',),'name-pool-capacity-v1':('*holdout*.jsonl',),
    'rule-memorization-v1':('*.jsonl',),'one-fact-name-roles-v1':('dev*.jsonl',),
    'size-complexity-v1':('dev.jsonl','test.jsonl'),'size-complexity-2fact-v1':('dev.jsonl','test.jsonl'),
    'prompt-direct-v1':('*.prompt-direct.jsonl',),
}


def public_extra():
    paths=set()
    for family,globs in SUPPLEMENT.items():
        files={p for wildcard in globs for p in (DIAG/family).glob(wildcard)}
        must(files,'missing documented public probes in '+family)
        paths.update(files)
    return sorted(paths)


def dialogs(row):
    text={m['content'] for m in row.get('messages',())}
    text.update(row[k] for k in ('question','answer','prompt','target','input','expected','gold_prefix')
                if isinstance(row.get(k),str))
    must(text,'cannot locate any actual dialog in row')
    return text


def scan_extra(candidates):
    matcher=NameMatcher(sorted(candidates))
    direct=set();names=set();result={}
    for p in public_extra():
        digest=hashlib.sha256();here=set();proper=set();count=0;hit_rows=0
        with p.open('rb') as fp:
            for line in fp:
                digest.update(line);row=json.loads(line);count+=1
                texts=dialogs(row)
                found={w for text in texts for w in matcher.hits(text)}
                if found:
                    here.update(found);hit_rows+=1
                for text in texts:
                    for clause in re.split(r'[。，；：？\n]',text):
                        if m:=PAIR.fullmatch(clause):
                            proper.update(m.groups())
                for field in ('pair','names'):
                    if isinstance(row.get(field),list):
                        proper.update(n for n in row[field] if isinstance(n,str) and HAN.fullmatch(n))
        direct.update(here);names.update(proper)
        result[p.relative_to(ROOT).as_posix()]={'sha256':digest.hexdigest(),'rows':count,'matched_rows':hit_rows,
                                               'distinct_candidate_substrings':len(here),'complete_graph_names':len(proper)}
    contained={w for n in names for w in parts(n) if w in candidates}
    contains={w for w in candidates if any(w[i:j] in names for i in range(len(w)) for j in range(i+1,len(w)+1))}
    return {'files':result,'candidate_in_dialog':len(direct),'candidate_contains_exact_entity':len(contains),
            'candidate_within_exact_entity':len(contained),'distinct_complete_entities':len(names)},direct|contains|contained,names


def save_words(path,words):
    value=('\n'.join(sorted(words))+'\n').encode() if words else b''
    if path.exists():must(path.read_bytes()==value,'word inventory changed')
    else:
        with path.open('xb') as f:
            f.write(value)
    return s0.sha(path)


def preflight():
    eligible=BASE_POLICY/'eligible-training-names.txt'
    must(s0.sha(eligible)==CANDIDATE_SHA,'unexpected first-cut name policy')
    pool=set(eligible.read_text(encoding='utf8').split())
    data,hits,proper=scan_extra(pool)
    info={'schema':'additional-open-training-name-screen-v1','original_pool_sha256':CANDIDATE_SHA,
          'policy_script_sha256':s0.sha(Path(__file__)),'eligible_names':len(pool),'sweep':data,
          'exclude_count':len(hits),'exclude_list_sha256':save_words(OUT/'additional-exclusions.txt',hits),
          'additional_complete_entities_sha256':save_words(OUT/'historical-open-entities.txt',proper)}
    save(OUT/'historical-guard-preflight.json',info)
    print('historical sweep',len(data['files']),len(hits),s0.sha(OUT/'historical-guard-preflight.json'),flush=True)


if __name__=='__main__':
    preflight()
