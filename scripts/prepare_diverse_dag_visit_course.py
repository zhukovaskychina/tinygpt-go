"""Materialize 6,000 controlled graph draws alongside the unchanged S120 and visiting-direct stream."""
from collections import Counter, defaultdict
from contextlib import ExitStack
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import random
import struct

from audit_held_name_exposure import NameMatcher
from audit_small_query_triad import parse
from audit_triad_visit_rename import records, parts, must
from audit_visit_rename_stream import s0, save
from depth_name_isolation import possible_reserved
from prepare_depth_course import raw
from prepare_diverse_dag_twohop import DEST, POLICY
from prepare_small_visit_rename import draw_aliases, question
from prepare_visit_path_premises import CELLS, ROLES
from prepare_twohop_premise_probe import questions
from visit_premise_loss import validate_group, trace_bytes

OUT = s0.DATA / 'diverse-dag-twohop-visits-v1'
CONTROL = s0.DATA / 'small-query-triad-visit-rename-v1'
ACTUAL = s0.OUT / 'anchored-small-triad-training-audit-20261202-v1/step-6000'
ORIG_PROOF = s0.OUT / 'triad-visit-rename-independent-20261202-v1/sampler.json'
NEIGHBOR = s0.OUT / 'diverse-dag-inventory-20261202-v1/local-overlap.json'
GATES = {256, 1000, 1024, 3000, 6000}
SEED = 'twohop-diverse-visit-v1/42'


def frozen(p, want):
    must(s0.sha(p) == want, 'frozen source differs: '+str(p)); return p


def schedule(families):
    owner = defaultdict(list)
    for sc, info in families.items():
        if info['split']=='train':owner[info['family']].append(sc)
    must(len(owner)==48 and all(len(x)==6 for x in owner.values()), 'unexpected DAG families')
    visits=[]; bags={}; seen=Counter()
    for cycle in range(125):
        order=sorted(owner)
        random.Random(f'{SEED}/round/{cycle}').shuffle(order)
        for fam in order:
            if cycle%6==0:
                bags[fam]=sorted(owner[fam])
                random.Random(f'{SEED}/instances/{fam}/{cycle//6}').shuffle(bags[fam])
            sc=bags[fam][cycle%6];seen[sc]+=1;visits.append((sc, seen[sc]))
    must(Counter(seen.values())=={20:48,21:240}, 'unbalanced DAG instance draws')
    phases={}
    for kind in ('fork','collider','disconnected'):
        # Twenty visits give exactly five per presentation. Distribute the additional
        # 21st presentations evenly inside each mechanism and to within one per family.
        included=sorted({info['family'] for info in families.values() if info['split']=='train' and info['unknown']==kind})
        running=0
        for fam in included:
            members=sorted(owner[fam],key=lambda sc:hashlib.sha256((SEED+'/phase/'+sc).encode()).digest())
            for sc in members:
                if seen[sc]==21:
                    phases[sc]=running%4;running+=1
                else:phases[sc]=fam%4
        must(running%4==0,'unknown mechanism has incomparable extra presentations')
    return visits,phases


def make_aux(step, scene, visit, block, phase):
    rep,world=CELLS[(visit-1+phase)%4]
    selected=[(i,r) for i,r in enumerate(block,24*step-12) if r['world']==world and r['representation']==rep]
    (f,forward),(b,reverse)=selected
    roles=list(ROLES[(step-1)%4:]+ROLES[:(step-1)%4])
    header=dict(step=step,base_scene=scene,scene=forward['scene'],visit=visit,stage=forward['stage'],
                layout=forward['layout'],representation=rep,world=world,source_forward_row_0based=f,
                source_reverse_row_0based=b,source_first_0based=24*step-12,first_aux_row_0based=4*step-4,roles=roles)
    by_role={r['role']:r for r in questions([forward, reverse], 'train-diverse-premises', set()) if r['hops']==1}
    aux=[]
    for i,role in enumerate(roles,4*step-4):
        r=by_role[role];r.pop('compact_training_prompt')
        r.update({k:header[k] for k in ('step','base_scene','visit','stage','representation','source_forward_row_0based','source_reverse_row_0based')})
        r.update(source_forward_id=forward['id'],source_reverse_id=reverse['id'],aux_row_0based=i)
        aux.append(r)
    validate_group(step,header,[None]*12+block,aux)
    return header, aux


def filtered_pool(controls, dev_rows, names):
    allowed=frozen(POLICY/'eligible-training-names.txt','fb60b04d51e13200ea1c7cc54898a4f06d39cd1a2efca8306333e90f39d7d64a')
    freqs=s0.read(frozen(s0.DATA/'char-identity-course-v1/character-frequencies.json',s0.read(POLICY/'source-policy.json')['character_frequency_sha256']))
    rank={ch:row['source_quartile'] for ch,row in freqs.items()}
    forbidden_text={p[i:i+width] for r in dev_rows for m in r['messages'] for p in [m['content']]
                    for i in range(len(p)) for width in (2,3,4) if i+width<=len(p)}
    lookup=NameMatcher(sorted(controls))
    buckets=defaultdict(list);rare={word:min(rank[ch] for ch in word) for word in names}
    for word in allowed.read_text(encoding='utf8').splitlines():
        if word in forbidden_text or word in names or any(lookup.hits('比'+word+'大吗')) or any(lookup.hits('比'+word+'小吗')):
            continue
        rare[word]=min(rank[ch] for ch in word);buckets[len(word),rare[word]].append(word)
    return buckets,rare,lookup


def build(dest):
    must(not dest.exists(), 'output already exists')
    src=frozen(DEST/'train.jsonl','5414ec39d4e9d8f69b6a5fa44861faea6425b5fbaf7ebeaa57f887426d523529')
    dev=frozen(DEST/'dev.jsonl','50adbcac83175f70c689a410db59801b810bf333a5e3dd721dd6ff7022d9e102')
    fam=frozen(DEST/'families.json','eb7e0ef7158285798c32849ec051bb93969811739259e622d99a2cb9df485dca')
    orig=frozen(CONTROL/'train.jsonl','cb805994b75c7683949ef92c1c5c4095999f2dc68ebf6dc15fd67f77401ebd9b')
    v0=frozen(CONTROL/'visits.jsonl','be0bdabfea664a9a359fc7858902f31a60b1d9d30e4e44319acf6b5d469e7b1f')
    control=s0.read(frozen(ORIG_PROOF,'936fc48d62daaba093615040684bd9a90455b9ed19765cae7ae21916d77c9ce1'))['gates']
    near=s0.read(frozen(NEIGHBOR,'8640aa044feea93d3ec3f74444ca05edb573180b3ca0f2c869d559cb62e25dbc'))
    families={r['scene']:r for r in s0.read(fam)}; dev_rows=list(records(dev))
    names_by_dev=defaultdict(set)
    for r in dev_rows:names_by_dev[r['scene']].update(parse(r['question'])[3])
    dev_names=set.union(*names_by_dev.values());must(len(dev_names)==906, 'wrong dev name roster')
    source=defaultdict(list);sources_by_rep=defaultdict(dict);base_names=set()
    for i,r in enumerate(records(src)):
        f,q,_,names,*_=parse(r['question'])
        source[r['scene']].append((i,r,f,q));base_names.update(names)
        sources_by_rep[r['scene']][r['representation']]=sorted(names)
    schedule_rows,phases=schedule(families);buckets,rare,lookup=filtered_pool(dev_names, dev_rows, base_names)
    protected=NameMatcher((POLICY/'protected-complete-names.txt').read_text(encoding='utf8').splitlines())
    seen_per_scene=defaultdict(set); all_q=set(); direct_exposure=Counter(); direct_hits=set(); new_aliases=Counter()
    aliases_rng=random.Random(SEED+'/same-length-rarest-character-quartile')
    trace={k:hashlib.sha256() for k in ('old','teachers','all','graph','logical_graph_sources_and_indices','unchanged_direct_jsonl','new_twohop_jsonl','premise_sources','unique_aux_indices')}
    strata=Counter();dist=Counter();gold=Counter();counts=Counter();families_seen=set();seen_fit=set();gates={}
    order=s0.read(ACTUAL/'inputs.json')
    with TemporaryDirectory(dir=dest.parent) as tmp:
        pack=Path(tmp)/'course';pack.mkdir();(pack/'premises').mkdir()
        with ExitStack() as stack:
            files={n:stack.enter_context((pack/(n+'.jsonl')).open('xb')) for n in ('train','visits','fit','premises/train','premises/updates')}
            old_rows=stack.enter_context(orig.open('rb'));old_visits=stack.enter_context(v0.open('rb'))
            draw=stack.enter_context((ACTUAL/'ordered-draws.bin').open('rb')); teachers=stack.enter_context((ACTUAL/'teachers.bin').open('rb'))
            for step,(scene,visit) in enumerate(schedule_rows,1):
                direct=list(islice(old_rows,12)); discarded=list(islice(old_rows,12))
                direct_visit=next(old_visits); next(old_visits)
                dv=json.loads(direct_visit);must(dv['stage']=='direct' and dv['step']==step and len(discarded)==12,'bad original visit')
                files['visits'].write(direct_visit); start=24*(step-1)
                byte_order=draw.read(720);mask=teachers.read(144)
                must(len(byte_order)==720 and len(mask)==144 and mask[-24:]==bytes(24),'bad old trace')
                ids=struct.iter_unpack('<BI',byte_order[600:]);old12=list(ids)[:12]
                must(old12==[(11,i) for i in dv['base_rows']], 'actual old direct schedule differs')
                trace['old'].update(byte_order[:600]);trace['teachers'].update(mask)
                trace['all'].update(byte_order[:600]+b''.join(struct.pack('<BI',11,i) for i in range(start,start+24)))
                trace['graph'].update(b''.join(struct.pack('<BI',0,i) for i in range(start,start+24)))
                for (prefix,i),byte in zip(old12,direct,strict=True):
                    trace['logical_graph_sources_and_indices'].update(struct.pack('<BI',0,i))
                    r=json.loads(byte);must(r['base_scene']==dv['scene'] and r['base_row']==i,'changed direct source')
                    hits=set(lookup.hits(r['question']))
                    if hits:direct_exposure['rows']+=1;direct_hits.update(hits)
                    files['train'].write(byte);trace['unchanged_direct_jsonl'].update(byte);gold[r['answer']]+=1
                alias=draw_aliases(sources_by_rep[scene],buckets,rare,seen_per_scene[scene],aliases_rng)
                new_aliases.update(n for d in alias.values() for n in d.values())
                sid=f'{scene}-visit-{visit:03d}'; block=[];idx=[]
                for i,original,f,q in source[scene]:
                    m=alias[original['representation']];text=question(f,q,m)
                    must(not possible_reserved(text) and not any(lookup.hits(text)) and not any(protected.hits(text)), 'protected name in actual main text')
                    key=hashlib.sha256(text.encode()).digest();must(key not in all_q,'duplicate new graph prompt');all_q.add(key)
                    changed={**original,'id':sid+'/'+original['id'].split('/',1)[1],'scene':sid,'group':sid+'/'+original['representation'],
                             'counterfactual_group':sid+'/'+original['representation']+'/'+original['cell'],'cohort':'train_source',
                             'base_scene':scene,'base_id':original['id'],'base_row':i,'visit':visit,'step':step,'family':families[scene]['family'],
                             'question':text,'messages':[{'role':'user','content':text},original['messages'][1]]}
                    block.append(changed);idx.append(i);line=raw(changed)
                    files['train'].write(line);trace['new_twohop_jsonl'].update(line);gold[changed['answer']]+=1
                    if visit==1:files['fit'].write(line)
                    trace['logical_graph_sources_and_indices'].update(struct.pack('<BI',1,i))
                files['visits'].write(raw(dict(step=step,stage='twohop',scene=scene,visit=visit,visit_scene=sid,first_row_0based=start+12,
                     rows=12,base_rows=idx,names=alias,family=families[scene]['family'],base_source='diverse-dag-twohop-v1/train.jsonl')))
                head,aux=make_aux(step,scene,visit,block,phases[scene])
                files['premises/updates'].write(raw(head))
                for r in aux:
                    text=r['question'];key=hashlib.sha256(text.encode()).digest()
                    must(key not in all_q and not any(lookup.hits(text)) and not any(protected.hits(text)), 'duplicate or protected premise')
                    all_q.add(key);files['premises/train'].write(raw(r));trace['premise_sources'].update(trace_bytes(head,r['aux_row_0based']))
                    trace['unique_aux_indices'].update(struct.pack('<I',r['aux_row_0based']));counts[r['answer']]+=1
                strata[head['layout']+'/'+head['representation']+'/'+head['world']]+=1
                dist[scene]+=1;families_seen.add(families[scene]['family']);seen_fit.add(scene)
                if step in GATES:
                    old=control[str(step)]
                    for k in ('old','teachers','all','graph'):must(trace[k].hexdigest()==old[k], 'physical baseline projection changed: '+k)
                    gates[str(step)]=dict(**{k:h.hexdigest() for k,h in trace.items()},teacher_total_tokens=old['teacher_total_tokens'],
                        unique_fit_scenes=len(seen_fit),families=len(families_seen),labels=dict(gold),premise_labels=dict(counts),
                        direct_literal_dev_names=len(direct_hits),scene_visit_histogram=dict(Counter(dist.values())),first_occurrence_fit_complete=len(seen_fit)==288)
            must(not any((old_rows.read(1),old_visits.read(1),draw.read(1),teachers.read(1))), 'trailing scheduled source')
        must(len(all_q)==96000 and len(dist)==288 and set(gold.values())=={48000} and counts=={'是':12000,'否':12000}, 'wrong final exposure')
        must(all(len(set(v))==1 for v in ([n for k,n in strata.items() if k.startswith(t+'/')] for t in ('fork','collider','disconnected'))),'unbalanced premises')
        aux=pack/'premises'
        save(aux/'manifest.json',dict(schema='small-query-visit-premises-v1',study='diverse-dag-twohop-visits-v1',deployment=False,steps=6000,
             source_sha256=s0.sha(pack/'train.jsonl'),source_visits_sha256=s0.sha(pack/'visits.jsonl'),cells=dict(strata),
             gates={s:{'ordered_source_and_aux_indices_sha256':g['premise_sources'],'aux_index_sha256':g['unique_aux_indices']} for s,g in gates.items()},
             files={n:{'sha256':s0.sha(aux/n)} for n in ('train.jsonl','updates.jsonl')}))
        whole_fam={r['weak_unrooted_family'] for r in families.values() if r['split']=='train'}
        dev_structure={r['weak_unrooted_family'] for r in families.values() if r['split']=='dev'}
        must(len(whole_fam)==48 and len(dev_structure)==18 and not whole_fam&dev_structure, 'source split leaks')
        seen_local=set(near['dev_family_ids_with_neighborhood_seen'])
        cohort={sc:dict(family=families[sc]['family'],local_seen=families[sc]['family'] in seen_local,
                        old_direct_exposed_names=sorted(ns&direct_hits),both_views_clean_of_old_direct=not ns&direct_hits)
                for sc,ns in sorted(names_by_dev.items())}
        save(pack/'dev-membership.json',dict(dev_sha256=s0.sha(dev),actual_complete_names_in_unchanged_direct=sorted(direct_hits),
             unchanged_direct_rows_with_hits=direct_exposure['rows'],new_dag_and_premises_rows_with_hits=0,scenes=cohort))
        save(pack/'sampler.json',dict(seed=SEED,logical_sources={'0':'small-query-triad-v1/train.jsonl','1':'diverse-dag-twohop-v1/train.jsonl'},
             logical_encoding='per step 12 direct then 12 DAG, little-endian <BI> source,row index',gates=gates))
        save(pack/'manifest.json',dict(schema='diverse-dag-twohop-visits-v1',deployment=False,training_started=False,
             parent=order['parent'],teachers=order['teachers'],teacher_sha256=order['teacher_sha256'],original_replay_sources=order['source_sha256'],
             real_control_inputs_sha256=s0.sha(ACTUAL/'inputs.json'),actual_control_draw_sha256=s0.sha(ACTUAL/'ordered-draws.bin'),actual_teacher_routes_sha256=s0.sha(ACTUAL/'teachers.bin'),
             old_source_sha256=s0.sha(orig),old_visits_sha256=s0.sha(v0),dag_source_sha256=s0.sha(src),families_sha256=s0.sha(fam),
             dev_sha256=s0.sha(dev),dev_neighborhood_sha256=s0.sha(NEIGHBOR),local_dev_family_ids_seen=sorted(seen_local),
             local_dev_family_ids_new=sorted(set(range(18))-seen_local),alias_pool_sha256=s0.sha(POLICY/'eligible-training-names.txt'),
             protected_name_ledger_sha256=s0.sha(POLICY/'protected-complete-names.txt'),alias_assignments=sum(new_aliases.values()),
             distinct_new_aliases=len(new_aliases),training_rows=144000,direct_rows=72000,dag_rows=72000,dag_scenes=288,dag_families=48,
             dag_visits_by_family=125,dag_visits_per_scene=dict(Counter(dist.values())),fit_first_visit_rows=3456,
             optional_premise_rows=24000,labels=dict(gold),premise_labels=dict(counts),replay_per_step=120,direct_per_step=12,dag_per_step=12,
             native_ce_denominator=144,teacher_denominator=120,graph_first_weight=.25,graph_first_denominator=24,optional_premise_denominator=4,
             code_sha256={p:s0.sha(Path(__file__).with_name(p)) for p in ('prepare_diverse_dag_visit_course.py','prepare_small_visit_rename.py',
                 'prepare_twohop_premise_probe.py','visit_premise_loss.py')},
             files={p.relative_to(pack).as_posix():s0.sha(p) for p in sorted(pack.rglob('*')) if p.is_file()}))
        pack.rename(dest)
    print(s0.sha(dest/'manifest.json'),flush=True)


if __name__=='__main__':
    build(OUT)
