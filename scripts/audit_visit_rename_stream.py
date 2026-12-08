"""Reconstruct the old and physically expanded triad streams without reading model scores."""
from collections import Counter
import hashlib
import json
import random
import struct
import sys
from pathlib import Path

import audit_anchored_plus_graph_sampler as s0
from audit_anchored_plus_small_graph_sampler import SmallStream, read_course, SMALL

ROOT = s0.ROOT
CONTROL = ROOT / 'out/anchored-S-plus-small-graph-144-sampler-20261202-v1/sampler-audit.json'
RECORDED = ROOT / 'out/anchored-small-triad-training-audit-20261202-v1/step-3000'
OUT = ROOT / 'out/triad-visit-rename-independent-20261202-v1'
U32 = struct.Struct('<I')


def save(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
    if path.exists():
        s0.require(path.read_bytes() == data, 'frozen receipt would change: ' + str(path))
    else:
        with path.open('xb') as fp:
            fp.write(data)


def scheduled_s():
    sys.path[:0] = [str(s0.S), str(s0.G), str(s0.TOOL)]
    import train_anchored_role_repair as s
    import g_role_trainer as g
    import twohop_tool_slot_plan as tool_module
    import chat_arithmetic_replay_plan as chat_module
    paths = s0.inputs()
    historical = s0.read(s0.HISTORY / 'terminal/train/run.json')
    s0.require({k:s0.sha(p) for k,p in paths.items()} == historical['source_rows_sha256'], 'S source drift')
    idx = {key:s0.Index(path,g.CAPS) for key,path in paths.items()}
    ok,banned = s.filtered_binding(paths['binding'],s0.DATA/'matched-binding-names-open-v1/cases.jsonl')
    s0.require(hashlib.sha256(b''.join(U32.pack(i) for i in banned)).hexdigest() ==
               historical['binding_excluded_indices_sha256'], 'changed S binding eligibility')
    chat = chat_module.ChatReplayPlan(s0.CHAT,paths['replay'],42,idx['replay'].by_cap['chat'])
    tool = tool_module.ToolSampler(paths['supplement'],42)
    rng,other = random.Random(42),random.Random('repaired-tools-v1/extra-chat/42')
    for step in range(1,6001):
        picks,bonus=s.sample(step,idx,idx['replay'],idx['supplement'],ok,chat,tool,rng,other)
        tool.tally.update(k for k,_ in bonus)
        s0.require(len(picks)==120, 'S lost a scheduled row')
        old=b''.join(s0.PACK.pack(s0.OLD_ORDER.index(key),i) for key,i,t in picks)
        teachers=bytes(s0.ROUTES[t] for _,_,t in picks)+bytes(24)
        tokens=Counter()
        for key,i,t in picks:
            if t is not None:
                tokens[t]+=idx[key].masks[i]
        yield old,teachers,tokens


def calculate():
    s0.require(s0.sha(CONTROL)=='f58f1023e13bb7980802f1519fca816406a4f23d6e00a6375b7eccc3bd88154d','wrong control sampler')
    control = s0.read(CONTROL)['plans']['triad-only']['gates']
    course=SmallStream(read_course(SMALL/'train.jsonl'))
    hashes={k:hashlib.sha256() for k in ('all','old','teachers','graph','control_all','control_graph','base_rows_u32')}
    tokens=Counter()
    nodes={}
    model_order=RECORDED/'ordered-draws.bin'
    recorded_teachers=RECORDED/'teachers.bin'
    recorded_scenes=RECORDED/'scene-draws.jsonl'
    s0.require(s0.sha(model_order)==control['3000']['all'] and s0.sha(recorded_teachers)==control['3000']['teachers'],'changed optimizer trace')
    with model_order.open('rb') as logged, recorded_teachers.open('rb') as routed, recorded_scenes.open('rb') as scenes:
        for step,(s,teachers,count) in enumerate(scheduled_s(),1):
            pair=course.draw(step)
            physical=range((step-1)*24,step*24)
            basis=[i for _,_,indices in pair for i in indices]
            old_full=s+b''.join(s0.PACK.pack(11,i) for i in basis)
            if step<=3000:
                s0.require(logged.read(720)==old_full and routed.read(144)==teachers and
                    json.loads(scenes.readline())=={'step':step,'source':'triad','scenes':[v[1] for v in pair]},f'real control differs at {step}')
            chunks={'all':s+b''.join(s0.PACK.pack(11,i) for i in physical),'old':s,'teachers':teachers,
                'graph':b''.join(s0.PACK.pack(0,i) for i in physical),'control_all':old_full,
                'control_graph':b''.join(s0.PACK.pack(0,i) for i in basis),'base_rows_u32':b''.join(U32.pack(i) for i in basis)}
            for key,data in chunks.items():
                hashes[key].update(data)
            tokens.update(count)
            if step in s0.NODES:
                checkpoint={k:v.hexdigest() for k,v in hashes.items()}
                for key, ref in (('old','old'),('teachers','teachers'),('control_graph','graph'),('control_all','all')):
                    s0.require(checkpoint[key]==control[str(step)][ref],f'control changed at {step} {ref}')
                s0.require(tokens==control[str(step)]['teacher_total_tokens'],'teacher denominator drift')
                nodes[str(step)]={**checkpoint,'teacher_total_tokens':dict(tokens),'unique_physical_rows':step*24}
        s0.require(not logged.read(1) and not scenes.read(1) and not routed.read(1),'unexpected extra control receipts')
    return {'schema':'triad-visit-rename-matched-stream-v1','source_order':[ *s0.OLD_ORDER,'graph','triad'],
        'encoding':'all/old/control_all are <BI> with original source IDs; graph/control_graph use <BI> with ID zero; base_rows_u32 uses <I>',
        'sampler_sha256':s0.sha(CONTROL),'real_first_3000_sha256':{p.name:s0.sha(p) for p in (model_order,recorded_scenes,recorded_teachers)},
        'gates':nodes,'script_sha256':s0.sha(Path(__file__))}


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    p=OUT/'sampler.json'
    save(p,calculate())
    print(p,s0.sha(p),flush=True)
