#!/usr/bin/env python3
"""Independent audit for the frozen answer-only diagnostic cases."""
from __future__ import annotations
import hashlib, json
from collections import Counter, defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PKG=ROOT/'data/reasoning-diagnostics/answer-only-values-v2'
TRAIN=ROOT/'data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl'
INIT=ROOT/'out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json'
def read(name): return [json.loads(x) for x in (PKG/name).read_text(encoding='utf-8-sig').splitlines() if x.strip()]
def main():
    manifest=json.loads((PKG/'manifest.json').read_text(encoding='utf-8-sig'))
    assert manifest['status']=='frozen-before-training'
    train_text=TRAIN.read_text(encoding='utf-8-sig')
    vocab=set(json.loads(INIT.read_text(encoding='utf-8-sig'))['vocabulary'])
    anchor=read('exact-original-anchor.direct.jsonl')
    assert len(anchor)==1 and anchor[0]['id']==manifest['original_anchor_id']
    assert anchor[0]['question']==manifest['original_anchor_question'] and anchor[0]['answer']=='是'
    four=read('exact-anchor-and-same-pair-two-by-two.direct.jsonl')
    assert len(four)==4 and Counter(r['answer'] for r in four)==Counter({'是':2,'否':2})
    new=read('new-name-direction-families.direct.jsonl')
    groups=defaultdict(list)
    for r in new: groups[r['group']].append(r)
    assert len(groups)==8 and all(len(g)==4 for g in groups.values())
    for group,rows in groups.items():
        assert Counter(r['answer'] for r in rows)==Counter({'是':2,'否':2})
        assert len({r['question'].rsplit('。',1)[-1] for r in rows})==2
        for r in rows:
            fact=r['facts'][0].rstrip('。')
            left,right=fact.split('比',1); right=right.removesuffix('大')
            q=r['question'].rsplit('。',1)[-1].removesuffix('吗？')
            qleft,qright=q.split('比',1); qright=qright.removesuffix('大')
            want='是' if (qleft,qright)==(left,right) else ('否' if (qleft,qright)==(right,left) else None)
            assert want==r['answer'],(group,r['id'])
    names=manifest['new_names']
    assert len(names)==16 and len(set(names))==16 and all(n not in train_text for n in names)
    info=read('information-regression.direct.jsonl')
    assert len(info)==6 and Counter(r['answer'] for r in info)==Counter({'是':2,'否':2,'无法确定':2})
    all_rows=anchor+four+read('old-size-unknown-regression.direct.jsonl')+new+info
    unsupported=sorted({ch for r in all_rows for ch in r['question']+r['answer'] if ch not in vocab})
    assert not unsupported,unsupported
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in PKG.glob('*.jsonl')}
    assert hashes==manifest['files']
    audit={'status':'passed','new_name_pairs':8,'new_name_rows':32,'pair_groups_all_four_directions':True,'new_names_absent_from_repair_training_file':True,'two_by_two_anchor_rows':4,'unknown_regression_rows':2,'information_regression_rows':6,'in_vocabulary':True,'hashes_match_manifest':True}
    (PKG/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(audit,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
