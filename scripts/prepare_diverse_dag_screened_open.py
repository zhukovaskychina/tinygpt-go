"""Freeze a new open name view of the 54 fixed DAG scenes after whole-text historical screening."""
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import hashlib
import json
import random

from audit_held_name_exposure import NameMatcher
from audit_small_query_triad import parse
from audit_triad_visit_rename import records,parts,must
from audit_visit_rename_open_body import dialogs
from audit_visit_rename_stream import s0,save
from depth_name_isolation import INITIAL,possible_reserved
from prepare_depth_course import raw
from prepare_diverse_dag_twohop import DEST,POLICY
from prepare_diverse_dag_visit_course import OUT as TRAIN, CONTROL, frozen
from prepare_small_visit_rename import question

OUT=s0.DATA/'diverse-dag-twohop-screened-open-v1'
SEED='matched-diverse-dag-open-20261202-v1'
S_ROOT=s0.OUT/'reasoning-expansion/clean-goal-20261201/weights'
ANCESTORS=(('A','002857'),('C','004134'),('F','013636'),('G','015954'),('I','021752'),('S','025654'))
OPEN_LOCK='50adbcac83175f70c689a410db59801b810bf333a5e3dd721dd6ff7022d9e102'


def sources():
    boundary=s0.OUT/'name-end-boundary-independent-20261202-v1/audit.json'
    public=s0.read(POLICY/'source-policy.json')
    bypath={}
    def add(p, sha, role):
        p=p.resolve()
        must(p.is_relative_to(s0.ROOT) and not any('seal' in x.lower() or 'private' in x.lower() for x in p.parts), 'unsafe external source')
        if p not in bypath:bypath[p]={'sha256':sha,'scopes':[]}
        must(bypath[p]['sha256']==sha,'conflicting frozen source hashes');bypath[p]['scopes'].append(role)
    for name,r in s0.read(boundary)['historical_open_term_exposure'].items():
        add(s0.ROOT/name,r['file_sha256'],'previously-audited-research-input-or-dictionary')
    for name,row in {**public['public_visible_files'],**public['separately_verified_historical_panels']}.items():
        add(s0.ROOT/name,row['sha256'],'previously-opened-public')
    for p in (CONTROL/'train.jsonl',s0.DATA/'small-query-visit-premises-v1/train.jsonl',
              s0.DATA/'small-query-triad-v1/train.jsonl',s0.DATA/'small-query-equal-degree-v1/train.jsonl',
              DEST/'train.jsonl',DEST/'dev.jsonl',TRAIN/'train.jsonl',TRAIN/'premises/train.jsonl'):
        add(p,s0.sha(p),'other-public-comparison-train-or-open')
    add(TRAIN/'train.jsonl',s0.read(TRAIN/'manifest.json')['files']['train.jsonl'],'prospective-complete-24-graph-rows')
    add(TRAIN/'premises/train.jsonl',s0.read(TRAIN/'manifest.json')['files']['premises/train.jsonl'],'prospective-complete-four-premises')
    for p in s0.inputs().values():add(p,s0.sha(p),'prospective-complete-old120-source')
    run1=s0.ROOT/'data/mixed-7m/v1/train.jsonl';add(run1,bypath[run1]['sha256'],'run1-complete-training-corpus')
    chain={};parent='d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e'
    # Every fingerprint from each chronologically linked formal weight sidecar must resolve locally.
    for label,stamp in ANCESTORS:
        m,=S_ROOT.glob('*'+stamp+'*.meta.json');d=s0.read(m)
        must(d['init']['sha256']==parent,'S ancestry broken at '+label)
        parent=d['checkpoint_sha256']
        digests={r['sha256'] for r in d['data'].values()}
        for digest in digests:
            ps=[p for p,x in bypath.items() if x['sha256']==digest]
            must(ps,'unresolved ancestor training fingerprint '+digest);add(ps[0],digest,'ancestor-'+label+'-complete-source')
        chain[label]=dict(checkpoint_sha256=parent,parent_sha256=d['init']['sha256'],formal_meta_sha256=s0.sha(m),
                          steps=d['steps_done'],source_sha256=sorted(digests))
    must(parent=='8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b','incorrect terminal ancestor')
    return bypath,chain


def proposals(rows,rank,proper):
    forbidden_parts=set.union(*(parts(n) for n in proper));banned=NameMatcher(sorted(proper))
    chars=defaultdict(list)
    for ch,k in sorted(rank.items()):
        if ch not in INITIAL and ch not in proper and ch not in '比大小吗问答。？：' and '\u3400'<=ch<='\u9fff':chars[k].append(ch)
    candidates={};universe=set();pre_names=set()
    for sid,group in groupby(rows,lambda r:r['scene']):
        ns=sorted({n for r in group for n in parse(r['question'])[3]});pre_names.update(ns)
        letters=sorted(set(''.join(ns)));rng=random.Random(SEED+'/'+sid)
        vocab={k:[c for c in v if c not in letters] for k,v in chars.items()};plans=[]
        for attempt in range(20000):
            mapping={}
            for k in sorted(vocab):
                src=[c for c in letters if rank[c]==k]
                mapping.update(zip(src,rng.sample(vocab[k],len(src)),strict=True))
            table={name:''.join(mapping[c] for c in name) for name in ns}
            if any(n in forbidden_parts or any(banned.hits('比'+n+'大吗')) or any(banned.hits('比'+n+'小吗'))
                   or possible_reserved(n) for n in table.values()):continue
            plans.append(table);universe.update(table.values())
            if len(plans)==48:break
        must(len(plans)==48,'too few controlled candidate permutations for '+sid)
        candidates[sid]=plans
    must(len(pre_names)==906 and len(candidates)==54,'unexpected open population')
    return candidates,universe


def scan_file(p,scopes,matcher,persona):
    hits=set();n=0
    if p.name.endswith('.jsonl.gz'):
        with gzip.open(p,'rb') as f:
            for row in map(json.loads,f):
                n+=1
                for pair in row['names'].values():
                    for group in pair:
                        for name in group:hits.update(matcher.hits(name))
        # Each compact opened depth renderer separates names by fixed comparison tokens or punctuation.
        for t in ('请根据已知信息回答。','比','大吗？','小吗？','答案：是。','答案：否。','答案：无法确定。'):
            hits.update(matcher.hits(t))
    elif p.suffix=='.txt':
        with p.open(encoding='utf8') as f:
            for line in f:n+=1;hits.update(matcher.hits(line))
    elif p.suffix=='.json':
        a=s0.read(p);must(isinstance(a,list) and all(isinstance(w,str) for w in a),'unexpected opened-name registry')
        for w in a:n+=1;hits.update(matcher.hits(w))
    else:
        force=any(k.startswith(('ancestor-','prospective-','run1-')) for k in scopes)
        for r in records(p):
            n+=1
            if 'messages' in r:
                ms=r['messages']
                if force:must(bool(ms),'empty historical training message')
                # The actual serializer brackets messages with punctuation and a line break.
                # Candidate names contain Han only and exclude all grammar tokens.
                for m in ms:hits.update(matcher.hits(m['content']))
            else:
                must(not force,'ancestral source lacks native messages')
                for s in dialogs(r):hits.update(matcher.hits(s))
        hits.update(matcher.hits(persona+'问：\n答：'))
    must(n>0,'empty scanned corpus '+str(p))
    return n,hits


def build():
    must(not OUT.exists(),'new screened panel already exists')
    src=frozen(DEST/'dev.jsonl',OPEN_LOCK);rows=list(records(src))
    guide=s0.read(POLICY/'source-policy.json')
    chars=s0.DATA/'char-identity-course-v1/character-frequencies.json'
    rank={c:v['source_quartile'] for c,v in s0.read(frozen(chars,guide['character_frequency_sha256'])).items()}
    proper=set(frozen(POLICY/'protected-complete-names.txt',guide['protected_names_sha256']).read_text(encoding='utf8').splitlines())
    proper.update(n for r in rows for n in parse(r['question'])[3])
    pools,universe=proposals(rows,rank,proper)
    matcher=NameMatcher(sorted(universe));paths,chain=sources();blocked=set();proof={};cached={}
    persona_path=s0.OUT/'small-query-triad-scorer-20261202-v1/persona.json'
    persona='角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'.format(**s0.read(persona_path))
    for i,(p,f) in enumerate(sorted(paths.items())):
        digest=f['sha256'];must(s0.sha(p)==digest,'changed historical source '+str(p))
        if digest not in cached:cached[digest]=scan_file(p,f['scopes'],matcher,persona)
        n,hits=cached[digest];blocked.update(hits)
        proof[p.relative_to(s0.ROOT).as_posix()]=dict(**f,records=n,candidate_names_found=len(hits))
        if i%20==0:print('screened_sources',i+1,'of',len(paths),flush=True)
    chosen={};names=set();subnames=set()
    for sc,pool in pools.items():
        for tab in pool:
            vals=set(tab.values());allparts=set.union(*(parts(n) for n in vals))
            if vals&blocked or vals&(names|subnames) or allparts&names:continue
            chosen[sc]=tab;names.update(vals);subnames.update(allparts);break
        must(sc in chosen,'failed frozen matched-name proposal after screening '+sc)
    must(len(names)==906 and names.isdisjoint(blocked),'inadequate held names')
    lookup=NameMatcher(sorted(names));guard=NameMatcher(sorted(proper));seen_q=set()
    families=[r for r in s0.read(DEST/'families.json') if r['split']=='dev']
    with TemporaryDirectory(dir=OUT.parent) as tmp:
        dest=Path(tmp)/'open';dest.mkdir()
        with (dest/'dev.jsonl').open('xb') as fp:
            for r in rows:
                f,q,edges,ns,gold,hops=parse(r['question']);table=chosen[r['scene']]
                txt=question(f,q,table);ff,qq,ee,actual,new_gold,new_hops=parse(txt)
                must(ff==tuple((table[a],table[b],c) for a,b,c in f) and qq==(table[q[0]],table[q[1]],q[2]) and
                     ee=={(table[a],table[b]) for a,b in edges} and (new_gold,new_hops)==(gold,hops),'surface control changed')
                must(set(lookup.hits(txt))=={table[n] for n in ns} and not any(guard.hits(txt)) and
                     not possible_reserved(txt) and txt not in seen_q and len(txt)==len(r['question']),'exposed name or grammar seam in public face')
                seen_q.add(txt)
                fp.write(raw({**r,'question':txt,'cohort':'screened-open-name-view','messages':[{'role':'user','content':txt},r['messages'][1]]}))
        save(dest/'mappings.json',chosen);save(dest/'families.json',families)
        save(dest/'screening.json',dict(schema='printed-novel-name-view-v1',scope='complete literal substring, including overlapping terms; open research use',
             candidates=len(universe),blocked_candidates=len(blocked),final_names=len(names),final_source_hits=0,
             selected_names_sha256=hashlib.sha256(('\n'.join(sorted(names))+'\n').encode()).hexdigest(),sources=proof,
             unique_source_files=len(cached),S_ancestry=chain,original_open_sha256=OPEN_LOCK,persona_sha256=s0.sha(persona_path),
             source_quartile_table_sha256=s0.sha(chars),protected_names_sha256=guide['protected_names_sha256'],
             native_seams='all selected names contain Han only and none contains 比大小吗问答 or any delimiter; persona and all message contents scanned',
             scope_limit='text substring in signed historical sources, including S ancestors and the registered run1 mixed corpus; not a claim about arbitrary unregistered external corpora'))
        save(dest/'manifest.json',dict(schema='diverse-dag-screened-open-v1',deployment=False,training_file=False,split='dev',rows=648,scenes=54,
             families=18,paired_source_sha256=OPEN_LOCK,source_train_manifest_sha256=s0.sha(TRAIN/'manifest.json'),
             generator_sha256=s0.sha(Path(__file__)),seed=SEED,files={p.name:s0.sha(p) for p in sorted(dest.iterdir())}))
        dest.rename(OUT)
    print(s0.sha(OUT/'manifest.json'),s0.sha(OUT/'dev.jsonl'),flush=True)


if __name__=='__main__':build()
