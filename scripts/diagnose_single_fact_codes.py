"""DATA ONLY counterexamples to identifiability; never a model or runtime solver."""
import argparse
import collections
import hashlib
import itertools
import json
from pathlib import Path

SOURCE='a4c8d06f3b94523239ee96616d840759642438ee8b392cd641d3ed8e81e68839'


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def coarse_size(row,mapping):
    a,b=row['facts'][0].removesuffix('大。').split('比')
    fact=(mapping[a],mapping[b]);query=(mapping[row['query_subject']],mapping[row['query_object']])
    # Ordered-match code, including an explicit yes-first convention on a
    # collapsed test edge. It is not asserted to be a valid logical world.
    return '是' if query==fact else '否' if query[::-1]==fact else '无法确定'


def coarse_information(row,mapping):
    actor=row['query_subject'];clause=row['facts'][0].removesuffix('。').removeprefix(actor)
    if clause.startswith('只能在'):places=clause.removeprefix('只能在').split('或')
    elif clause.startswith('在'):places=[clause.removeprefix('在')]
    else:raise ValueError('this diagnostic covers only the old course in/or facts')
    truth={mapping[p]==mapping[row['query_object']] for p in places}
    if row['question_negated']:truth={not value for value in truth}
    return '是' if truth=={True} else '否' if truth=={False} else '无法确定'


def run():
    root=Path('data/reasoning-single-fact/v1');manifest=root/'manifest.json'
    if digest(manifest)!=SOURCE:raise ValueError('frozen source changed')
    m=json.loads(manifest.read_bytes());data={};hashes={}
    for task in ('size','information'):
        data[task]={}
        for split in ('train','dev'):
            relative=f'{task}/{split}.direct.jsonl';p=root/relative
            if digest(p)!=m['files'][relative]['sha256']:raise ValueError('source bytes changed')
            data[task][split]=[json.loads(line) for line in p.read_text(encoding='utf-8').splitlines()];hashes[str(p)]=digest(p)
    size=data['size'];objects=sorted({r[k] for r in size['train'] for k in ('query_subject','query_object')})
    train_edges={tuple(sorted(r['facts'][0].removesuffix('大。').split('比'))) for r in size['train']}
    missing=sorted(set(itertools.combinations(objects,2))-train_edges);merges=[]
    for a,b in missing:
        mapping={o:o for o in objects};mapping[b]=a
        scores={split:[sum(coarse_size(r,mapping)==r['answer'] for r in rows),len(rows)] for split,rows in size.items()}
        merges.append(dict(merged=[a,b],mapping=mapping,scores=scores))
    info=data['information'];graph=collections.defaultdict(set)
    for r in info['train']:
        clause=r['facts'][0].removesuffix('。').removeprefix(r['query_subject'])
        if clause.startswith('只能在'):
            a,b=clause.removeprefix('只能在').split('或');graph[a].add(b);graph[b].add(a)
    colors={}
    for start in sorted(graph):
        if start in colors:continue
        colors[start]=0;todo=[start]
        while todo:
            node=todo.pop()
            for neighbor in sorted(graph[node]):
                value=1-colors[node]
                if neighbor in colors and colors[neighbor]!=value:raise ValueError('contrast graph is not bipartite')
                if neighbor not in colors:colors[neighbor]=value;todo.append(neighbor)
    info_scores={split:[sum(coarse_information(r,colors)==r['answer'] for r in rows),len(rows)] for split,rows in info.items()}
    return dict(note='OFFLINE DATA BASELINES ONLY. No checkpoint/inference/held data read. Existence does NOT show the neural model actually uses these codes. It shows these finite tests do not uniquely force token identity/general semantics.',
        manifest_sha256=SOURCE,input_sha256=hashes,script_sha256=digest(Path(__file__)),
        size=dict(objects=objects,training_fact_unordered_pairs=len(train_edges),unobserved_unordered_pairs=missing,single_pair_merge_counterexamples=merges,
                  interpretation='All old unknown cases use disjoint endpoint sets. Merging one never-compared object pair can retain every training label. Shared-endpoint unknown contrasts are absent.'),
        information=dict(place_contrast_edges=[list(e) for e in sorted({tuple(sorted((a,b))) for a in graph for b in graph[a]})],
                         two_color_mapping=colors,scores=info_scores,
                         interpretation='Only the paired place contrasts are required. A two-code place representation can pass both existing folds; this is not proof of eight-way identity or outside-candidate semantics.'))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    if args.out.exists():raise ValueError('preserve diagnostic')
    result=run();args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Size merge alternatives:',[(x['merged'],x['scores']) for x in result['size']['single_pair_merge_counterexamples']])
    print('Info two-code scores:',result['information']['scores'])
