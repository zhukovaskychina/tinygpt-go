"""Verbatim known-only warm-up view; never a complete three-way benchmark."""
import argparse
import collections
import hashlib
import json
from pathlib import Path


def sha(raw):return hashlib.sha256(raw).hexdigest()


def select_known(raw,step,split,mode):
    selected=[];rows=[];identities=set()
    for line in raw.splitlines(keepends=True):
        if not line.strip():continue
        row=json.loads(line)
        if row['task']!='size' or row['curriculum_step']!=step or row['split']!=split or row['answer_format']!=mode:
            raise ValueError('Source course/split/protocol mismatch')
        if row['answer'] not in ('是','否','无法确定') or row['id'] in identities:raise ValueError('Invalid class or duplicate ID')
        identities.add(row['id'])
        if row['answer']!='无法确定':selected.append(line);rows.append(row)
    groups=collections.Counter(row['counterfactual_group'] for row in rows)
    labels=collections.Counter(row['answer'] for row in rows)
    if not groups or any(n!=4 for n in groups.values()):raise ValueError('Incomplete four-row known cohort')
    if set(labels)!={'是','否'} or len(set(labels.values()))!=1:raise ValueError('Unbalanced known classes')
    if len(rows)*3!=len(identities)*2:raise ValueError('Expected exact known two-thirds of source rows')
    return b''.join(selected),rows


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',default='data/babi-size-threeway/v4-topology');parser.add_argument('--out',default='data/size-topology-known/v1')
    args=parser.parse_args();source=Path(args.source);out=Path(args.out)
    if out.exists() or out.resolve().is_relative_to(source.resolve()):raise ValueError('Preserve existing data')
    manifest_raw=(source/'manifest.json').read_bytes();manifest=json.loads(manifest_raw)
    prepared={};entries={};stats={};owners={}
    for step in (1,2):
        for split in ('train','dev','holdout'):
            for mode in ('direct','proof'):
                name=f'curriculum/size-step{step}.{split}.{mode}.jsonl';raw=(source/name).read_bytes()
                if sha(raw)!=manifest['files'][name]['sha256']:raise ValueError('Source SHA mismatch')
                selected,rows=select_known(raw,step,split,mode);prepared[name]=selected
                entries[name]=dict(sha256=sha(selected),rows=len(rows),split=split,format=mode,source_sha256=sha(raw))
                if mode=='direct':
                    for row in rows:
                        for key in ('group','fact_scene','root_source_world'):
                            if owners.setdefault((key,row[key]),split)!=split:raise ValueError('Source lineage crosses splits')
                    stats[f'step{step}.{split}']=dict(rows=len(rows),parents=len({r['counterfactual_group'] for r in rows}),
                        connected_groups=len({r['group'] for r in rows}),labels=dict(collections.Counter(r['answer'] for r in rows)))
    for name in ('vocabulary.txt','persona.json'):
        raw=(source/name).read_bytes()
        if sha(raw)!=manifest['files'][name]['sha256']:raise ValueError('Inventory/persona SHA mismatch')
        prepared[name]=raw;entries[name]=dict(sha256=sha(raw),bytes=len(raw))
    out.mkdir(parents=True)
    for name,raw in prepared.items():
        path=out/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    report=dict(version='size-topology-known-v1',source=str(source),source_manifest_sha256=sha(manifest_raw),script_sha256=sha(Path(__file__).read_bytes()),
                files=entries,buckets=stats,policy='Exact source JSONL rows with known labels only; same inputs/targets/IDs/worlds/families',
                limitation='Warm-up only: root-adjacency heuristic can solve this known-only view. Success is not three-way reasoning acceptance.',
                holdout_policy='Subset of existing held family, not a new independent test',training_performed=False,inference_used=False)
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
