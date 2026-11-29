"""Verbatim positive-query subset for a within-task curriculum experiment.

No rewriting, solving, model execution, or new independent test examples.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path


def sha(raw):return hashlib.sha256(raw).hexdigest()


def select_positive(raw,split,mode,expected_cohort_rows=6):
    selected=[];parsed=[];identities=set()
    for line in raw.splitlines(keepends=True):
        if not line.strip():continue
        row=json.loads(line)
        if row['task']!='information' or row['curriculum_step']!=1 or row['split']!=split or row['answer_format']!=mode:
            raise ValueError('Source course/split/protocol mismatch')
        if type(row.get('question_negated')) is not bool:raise ValueError('Polarity must be a Boolean')
        if row['id'] in identities:raise ValueError('Duplicate source ID')
        identities.add(row['id'])
        if not row['question_negated']:selected.append(line);parsed.append(row)
    groups=collections.Counter(row['counterfactual_group'] for row in parsed)
    labels=collections.Counter(row['answer'] for row in parsed)
    if not groups or any(count!=expected_cohort_rows for count in groups.values()):raise ValueError('Incomplete positive-query cohort')
    if set(labels)!=set(('是','否','无法确定')) or len(set(labels.values()))!=1:raise ValueError('Unbalanced label inventory')
    if len(parsed)*2!=len(identities):raise ValueError('Expected exact half of original polarity-balanced source')
    return b''.join(selected),parsed


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',default='data/babi-zh-stage12/v5-counterfactual')
    parser.add_argument('--out',default='data/babi-information-positive/v1')
    args=parser.parse_args();source=Path(args.source);out=Path(args.out)
    if out.exists() or out.resolve().is_relative_to(source.resolve()):raise ValueError('Preserve existing data')
    raw_manifest=(source/'manifest.json').read_bytes();manifest=json.loads(raw_manifest)
    prepared={};entries={};stats={};owners={}
    for split in ('train','dev','holdout'):
        for mode in ('direct','proof'):
            original=f'symbolic/curriculum/information-step1.{split}.{mode}.jsonl'
            raw=(source/original).read_bytes()
            if sha(raw)!=manifest['files'][original]['sha256']:raise ValueError('Source SHA mismatch')
            selected,rows=select_positive(raw,split,mode)
            name=f'curriculum/information-step1.{split}.{mode}.jsonl';prepared[name]=selected
            entries[name]=dict(sha256=sha(selected),rows=len(rows),split=split,format=mode,
                               source_file=original,source_sha256=sha(raw))
            if mode=='direct':
                for row in rows:
                    for key in ('group','fact_scene','root_source_world'):
                        identity=key,row[key]
                        if owners.setdefault(identity,split)!=split:raise ValueError('Source lineage crosses splits')
                stats[split]=dict(rows=len(rows),parents=len({row['counterfactual_group'] for row in rows}),
                                  connected_groups=len({row['group'] for row in rows}),
                                  labels=dict(collections.Counter(row['answer'] for row in rows)))
    for name in ('vocabulary.txt','persona.json'):
        raw=(source/name).read_bytes()
        if sha(raw)!=manifest['files'][name]['sha256']:raise ValueError('Inventory/persona SHA mismatch')
        prepared[name]=raw;entries[name]=dict(sha256=sha(raw),bytes=len(raw))
    out.mkdir(parents=True)
    for name,raw in prepared.items():
        path=out/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    report=dict(version='information-positive-v1',source=str(source),source_manifest_sha256=sha(raw_manifest),
                script_sha256=sha(Path(__file__).read_bytes()),files=entries,buckets=stats,
                policy='Exact byte-for-byte source rows with question_negated=false; same IDs, targets, worlds and source splits',
                holdout_policy='Subset of existing V5 held family; not a new independent test',
                training_performed=False,inference_used=False)
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
