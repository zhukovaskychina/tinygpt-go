"""Freeze the S120 + 24 small-graph samplers before reading their model scores."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys

import audit_anchored_plus_graph_sampler as prior

STAGES = ('direct', 'turn', 'rewire')
PLANS = ('triad-only', 'triad-1000-then-k')
SMALL = prior.DATA / 'small-query-triad-v1'
OLD_PROOF = prior.OUT / 'anchored-S-plus-K-144-sampler-20261202-v1/sampler-audit.json'
DEST = prior.OUT / 'anchored-S-plus-small-graph-144-sampler-20261202-v1/sampler-audit.json'


def read_course(path):
    manifest=prior.read(path.with_name('manifest.json'))['files']
    registered=prior.read(path.with_name('train-index.json'))
    prior.require(prior.sha(path)==manifest['train.jsonl']['sha256']=='74cd7d59f4463eed8e10bef8e3d41c0296b45dfe4a6c7ffb9052234b5ca3573f' and
                  prior.sha(path.with_name('train-index.json'))==manifest['train-index.json']['sha256'] and len(registered)==360, 'changed small graph inputs')
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    prior.require(len(rows) == 4320 and len({r['id'] for r in rows}) == 4320, 'small course size or ID mismatch')
    by_stage = {k: [] for k in STAGES}
    seen = set()
    expected = {(v,w,c) for v in ('base','augmented') for w in ('positive','negative','unknown') for c in ('forward','reverse')}
    for offset in range(0,len(rows),12):
        block = rows[offset:offset+12]
        stage, scene = block[0]['stage'], block[0]['scene']
        prior.require(registered[offset//12]=={'scene':scene,'stage':stage,'first_row_0based':offset,'rows':12},'small index disagrees with JSONL')
        prior.require(stage in STAGES and scene not in seen and all((r['stage'],r['scene'])==(stage,scene) for r in block), 'partial/repeated small scene')
        cells = {(r['representation'],r['world'],r['cell']) for r in block}
        prior.require(cells == expected and Counter(r['answer'] for r in block)=={'是':4,'否':4,'无法确定':4}, 'incomplete small triad')
        for r in block:
            ans = '无法确定' if r['world']=='unknown' else ('是' if (r['world']=='positive')==(r['cell']=='forward') else '否')
            prior.require(r['answer']==ans, 'gold triad does not match world and query direction')
        seen.add(scene);by_stage[stage].append((scene,tuple(range(offset,offset+12))))
    prior.require(all(len(items)==120 for items in by_stage.values()), 'incorrect stage count')
    return by_stage


class SmallStream:
    def __init__(self, course):
        self.course = course
        self.rng = {key: random.Random(f'42/small-S-K/{key}') for key in STAGES}
        self.bags = {key: [] for key in STAGES}

    def draw(self, step):
        pair = []
        for key in ('direct','turn' if step%2 else 'rewire'):
            if not self.bags[key]:
                self.bags[key] = self.course[key].copy()
                self.rng[key].shuffle(self.bags[key])
            scene, rows = self.bags[key].pop()
            pair.append((key,scene,rows))
        return pair


def simulate(small):
    prior.require(prior.sha(OLD_PROOF)=='f1d6edbb610fa38bd3e1cdc107c924a16b865120d6726c34f04a9c193087830c', 'old S/K sampler proof changed')
    old_proof = prior.read(OLD_PROOF)
    prior.require(prior.sha(Path(prior.__file__)) == old_proof['sampler_sha256']['audit'], 'S audit changed')
    sys.path[:0] = [str(prior.S),str(prior.G),str(prior.TOOL),str(prior.K)]
    import train_anchored_role_repair as s
    import train_k_paired_structures as k
    import g_role_trainer as native
    import chat_arithmetic_replay_plan as cp
    import twohop_tool_slot_plan as tp
    for key,mod in (('S',s),('K',k),('native',native),('chats',cp),('tools',tp)):
        prior.require(prior.sha(Path(mod.__file__))==old_proof['sampler_sha256'][key], 'changed sampler: '+key)
    paths = prior.inputs()
    source_hashes = {key:prior.sha(path) for key,path in paths.items()}
    prior.require(all(old_proof['source_sha256'][key]==val for key,val in source_hashes.items()), 'S source changed')
    indexes = {key:prior.Index(path,native.CAPS) for key,path in paths.items()}
    matched = prior.DATA/'matched-binding-names-open-v1/cases.jsonl'
    eligible,banned = s.filtered_binding(paths['binding'],matched)
    import struct
    prior.require(hashlib.sha256(b''.join(struct.pack('<I',i) for i in banned)).hexdigest()==old_proof['proven_from_original_S']['excluded_indices_sha256'], 'old binding exclusions changed')
    chat = cp.ChatReplayPlan(prior.CHAT,paths['replay'],42,indexes['replay'].by_cap['chat'])
    tool = tp.ToolSampler(paths['supplement'],42)
    rng,extra = random.Random(42),random.Random('repaired-tools-v1/extra-chat/42')
    course = read_course(small/'train.jsonl')
    graph = k.load_graph(prior.GRAPH)
    prior.require(prior.sha(prior.GRAPH/'train.jsonl')==old_proof['source_sha256']['graph'] and prior.sha(prior.GRAPH/'scenes.json')==old_proof['sampler_sha256']['graph_scene_index'], 'K graph differs')
    # Both plans share all S and teacher bytes. K RNG is untouched for the first 1,000 updates.
    small_stream = SmallStream(course);big_stream = k.Stream(graph,42)
    order = {key:i for i,key in enumerate((*prior.OLD_ORDER,'graph','triad'))}
    digests = {plan:{k:hashlib.sha256() for k in ('all','graph')} for plan in PLANS}
    totals = {plan:Counter() for plan in PLANS};visits = {plan:Counter() for plan in PLANS};stage_counts={plan:Counter() for plan in PLANS}
    old_hash,teacher_hash = hashlib.sha256(),hashlib.sha256();tokens,routes=Counter(),Counter()
    gates={plan:{} for plan in PLANS};record=prior.HISTORY/'terminal/train/ordered-draws.bin'
    with record.open('rb') as original:
        for step in range(1,max(prior.NODES)+1):
            picks,bonus=s.sample(step,indexes,indexes['replay'],indexes['supplement'],eligible,chat,tool,rng,extra)
            tool.tally.update(key for key,_ in bonus)
            prior.require(len(picks)==120,'wrong S batch size')
            old=b''.join(prior.PACK.pack(order[key],i) for key,i,_ in picks);old_hash.update(old)
            if step<=1024:prior.require(original.read(600)==old,f'S optimizer differs at update {step}')
            codes=bytes(prior.ROUTES[teacher] for _,_,teacher in picks)+bytes(24);teacher_hash.update(codes);routes.update(codes)
            for key,i,teacher in picks:
                if teacher is not None:tokens[teacher]+=indexes[key].masks[i]
            small_pair=small_stream.draw(step)
            if step>1000:
                big_pair=[(g['kind'],g['scene'],tuple(i for rep in ('base','augmented') for i in g['representations'][rep])) for g in big_stream.draw()]
            for plan in PLANS:
                src='graph' if plan==PLANS[1] and step>1000 else 'triad';pair=big_pair if src=='graph' else small_pair
                rows=[i for _,_,items in pair for i in items];prior.require(len(set(rows))==24,'not two complete distinct scenes')
                cell=digests[plan];cell['all'].update(old+b''.join(prior.PACK.pack(order[src],i) for i in rows));cell['graph'].update(b''.join(prior.PACK.pack(0,i) for i in rows))
                totals[plan].update(key for key,_,_ in picks);totals[plan][src]+=24;visits[plan].update((src,stage,scene) for stage,scene,_ in pair);stage_counts[plan].update(stage for stage,_,_ in pair)
                if step in prior.NODES:
                    prev=old_proof['gates'][str(step)]
                    prior.require(old_hash.hexdigest()==prev['old'] and teacher_hash.hexdigest()==prev['teachers'] and tokens==prev['teacher_total_tokens'],'old teacher or S prefix differs')
                    hist={}
                    for stage in stage_counts[plan]:
                        counts=[n for (_,tag,_),n in visits[plan].items() if tag==stage];hist[stage]=dict(sorted(Counter(counts).items()))
                    gates[plan][str(step)]={'all':cell['all'].hexdigest(),'old':old_hash.hexdigest(),'graph':cell['graph'].hexdigest(),'teachers':teacher_hash.hexdigest(),
                        'teacher_total_tokens':dict(tokens),'teacher_row_counts':{key or 'none':routes[code] for key,code in prior.ROUTES.items()},'source_rows_consumed':dict(totals[plan]),
                        'scene_visits_by_stage':dict(stage_counts[plan]),'scene_visit_histograms':hist}
        prior.require(not original.read(1),'S trace too long')
    prior.require(all(gates[PLANS[0]][str(i)]==gates[PLANS[1]][str(i)] for i in (256,1000)) and gates[PLANS[0]]['1024']['all']!=gates[PLANS[1]]['1024']['all'], 'wrong transition')
    return {'schema':'S120-small24-sampler-v1','source_order':list(order),'batch':144,'seed':42,'switch_after_step':1000,
            'small_rng_seed_pattern':'42/small-S-K/{stage}','source_sha256':source_hashes|{'graph':old_proof['source_sha256']['graph'],'triad':prior.sha(small/'train.jsonl')},
            'small_index_sha256':prior.sha(small/'train-index.json'),'small_manifest_sha256':prior.sha(small/'manifest.json'),
            'old_proof_sha256':prior.sha(OLD_PROOF),'original_S_actual_prefix_sha256':prior.sha(record),'audit_script_sha256':prior.sha(Path(__file__)),
            'plans':{plan:{'gates':gates[plan]} for plan in PLANS}}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--pack',type=Path,default=SMALL);parser.add_argument('--out',type=Path,default=DEST);parser.add_argument('--verify',action='store_true')
    args=parser.parse_args();result=simulate(args.pack);payload=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
    if args.verify:prior.require(args.out.read_bytes()==payload,'frozen sampler proof differs')
    else:
        args.out.parent.mkdir(exist_ok=True,parents=True)
        with args.out.open('xb') as fp:fp.write(payload)
    print(args.out,prior.sha(args.out),flush=True)
