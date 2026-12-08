"""Independently recover rooted and unrooted graphs directly from the printed equal-degree Chinese cases."""
from collections import Counter,defaultdict,deque
from functools import lru_cache
import hashlib
from itertools import permutations
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1];PACK=ROOT/'data/reasoning-diagnostics/small-query-equal-degree-v1'
DEST=ROOT/'out/equal-degree-triad-independent-20261202-v1/audit.json'
ORDER=('train','fit','open','fit-sham','open-sham');WORLDS=('positive','negative','unknown')


def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def relation(text):
    match=re.fullmatch(r'([^比大小。？]+)比([^比大小。？]+)([大小])',text);assert match,text
    a,b,cmp=match.groups();assert a!=b
    return (a,b) if cmp=='大' else (b,a)


def parse(row):
    text=row['messages'][0]['content'];assert text==row['question'] and text.startswith('请根据已知信息回答。') and text.endswith('吗？')
    *facts,question=text.removeprefix('请根据已知信息回答。').removesuffix('吗？').split('。')
    edges=tuple(relation(s) for s in facts);query=relation(question);nodes=tuple(sorted({n for e in edges for n in e}));n=len(nodes)
    assert len(set(edges))==len(edges) and set(query)<=set(nodes) and n=={'direct5':5,'two6':6}[row['stage']]
    adj={a:{v for u,v in edges if u==a} for a in nodes};degrees={a:(sum(1 for e in edges if e[1]==a),len(adj[a])) for a in nodes}
    assert all(degrees[s]==(1,1) for s in query)
    def bfs(source):
        queue=deque([source]);dist={source:0}
        while queue:
            at=queue.popleft()
            for v in adj[at]:
                assert v!=source,'cycle'
                if v not in dist:dist[v]=dist[at]+1;queue.append(v)
        return dist
    reach={a:bfs(a) for a in nodes};start,end=query;forward=reach[start].get(end);back=reach[end].get(start)
    assert not (forward and back)
    gold='是' if forward else '否' if back else '无法确定';assert row['answer']==gold and row['messages'][1]['content']=='答案：'+gold+'。'
    depth=forward or back or 0
    assert depth in (0,{'direct5':1,'two6':2}[row['stage']]);world=row['world'];cell=row['cell'];assert world in WORLDS and cell in ('forward','reverse')
    expected='无法确定' if world=='unknown' else '是' if ((world=='positive')==(cell=='forward')) else '否';assert gold==expected
    ix={a:i for i,a in enumerate(nodes)};numbered=tuple(sorted((ix[u],ix[v]) for u,v in edges))
    return {'edges':edges,'facts':tuple(facts),'query':query,'query_text':question,'nodes':nodes,'degrees':degrees,'canonical':canonical(n,numbered),'depth':depth,'answer':gold}


@lru_cache(maxsize=None)
def canonical(n,edges):
    return min(sum(1<<(p[u]*n+p[v]) for u,v in edges) for p in permutations(range(n)))


def main():
    manifest=json.loads((PACK/'manifest.json').read_bytes())['files'];metrics={};scenes={};form=defaultdict(set)
    for split in ORDER:
        p=PACK/(split+'.jsonl');assert digest(p)==manifest[p.name]['sha256'];typed={};rows=Counter();depths=Counter();ids=set();qs=set()
        with p.open('rb') as f:
            for row in map(json.loads,f):
                v=parse(row);key=(row['scene'],row['representation'],row['world'],row['cell']);assert key not in typed and row['id'] not in ids and row['question'] not in qs
                ids.add(row['id']);qs.add(row['question']);typed[key]=v;rows[row['stage']]+=1;depths[(row['stage'],v['depth'])]+=1
                form[row['stage']].add(v['canonical'])
        grouped=defaultdict(dict)
        for (sid,rep,world,cell),v in typed.items():grouped[sid,rep][world,cell]=v
        for (sid,rep),by in grouped.items():
            assert set(by)=={(w,c) for w in WORLDS for c in ('forward','reverse')};base=by['positive','forward']
            for w in WORLDS:
                fw,rv=by[w,'forward'],by[w,'reverse'];assert fw['facts']==rv['facts'] and fw['query']==rv['query'][::-1]
                assert fw['query_text']==base['query_text'] and fw['degrees']==base['degrees'] and fw['canonical']==base['canonical']
            pos=by['positive','forward'];neg=by['negative','forward'];unk=by['unknown','forward'];assert len({frozenset(v['edges']) for v in (pos,neg,unk)})==3
        if split.endswith('sham'):
            original=scenes[split.split('-')[0]]
            for (sid,rep,world,cell),v in typed.items():
                assert rep=='sham';ref=original[(sid,'base',world,cell)]
                assert v['query_text']==ref['query_text'] and v['facts']!=ref['facts'] and Counter(v['facts'])==Counter(ref['facts']) and v['answer']==ref['answer']
        else:
            for sid,_,_,_ in typed:
                base=typed[sid,'base','positive','forward'];aug=typed[sid,'augmented','positive','forward']
                assert set(base['nodes']).isdisjoint(aug['nodes']) and base['canonical']==aug['canonical']
        assert len(ids)==manifest[p.name]['rows'] and len({k[0] for k in typed})==manifest[p.name]['scenes'];scenes[split]=typed
        metrics[split]={'sha256':digest(p),'scenes':manifest[p.name]['scenes'],'rows_by_stage':dict(rows),'counts_by_stage_and_proved_distance':{f'{s}/{d}':v for (s,d),v in sorted(depths.items())}}
    assert scenes['fit'].keys()<=scenes['train'].keys() and not set(x[0] for x in scenes['train'])&set(x[0] for x in scenes['open'])
    out={'schema':'equal-degree-printed-directed-graphs-v1','manifest_sha256':digest(PACK/'manifest.json'),'auditor_sha256':digest(Path(__file__)),
         'counts':metrics,'unrooted_canonical_adjacency_ids_by_stage':{k:sorted(v) for k,v in form.items()},'all_checks_pass':True}
    enc=(json.dumps(out,ensure_ascii=False,indent=2)+'\n').encode();DEST.parent.mkdir(exist_ok=True,parents=True)
    if DEST.exists():assert DEST.read_bytes()==enc
    else:
        with DEST.open('xb') as f:f.write(enc)
    print(DEST,digest(DEST),out['unrooted_canonical_adjacency_ids_by_stage'])


if __name__=='__main__':main()
