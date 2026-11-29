"""Explicit offline corpus exclusion. Never runs a model or changes the source."""
import argparse
import collections
import hashlib
import json
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def select_rows(buckets, blocked_stories):
    stories, worlds = set(blocked_stories), set()
    all_rows = [row for rows in buckets.values() for row in rows]
    while True:
        before = len(stories), len(worlds)
        for row in all_rows:
            identities = {row['fact_scene'], row['root_source_world']}
            if row['source_story_group'] in stories or identities & worlds:
                stories.add(row['source_story_group'])
                worlds.update(identities)
        if before == (len(stories), len(worlds)):
            break
    result = {}
    stats = dict(blocked_stories=sorted(stories), blocked_worlds=sorted(worlds),
                 removed_by_lineage=0, removed_for_training_balance=0, buckets={})
    for name, rows in buckets.items():
        kept = [r for r in rows if r['source_story_group'] not in stories and
                r['fact_scene'] not in worlds and r['root_source_world'] not in worlds]
        removed = len(rows)-len(kept)
        stats['removed_by_lineage'] += removed
        if not name.endswith('.train') and removed:
            raise ValueError('Policy would alter development/holdout; review before exporting')
        if name.endswith('.train'):
            groups = collections.defaultdict(list)
            for row in kept:
                groups[row['answer']].append(row)
            expected = {r['answer'] for r in rows}
            if set(groups) != expected or not groups:
                raise ValueError('Exclusion emptied a training class')
            count = min(map(len, groups.values()))
            ids = {r['id'] for values in groups.values() for r in
                   sorted(values, key=lambda r: digest(r['id'].encode()))[:count]}
            balanced = [r for r in kept if r['id'] in ids]
            stats['removed_for_training_balance'] += len(kept)-len(balanced)
            kept = balanced
        result[name] = kept
        stats['buckets'][name] = dict(rows=len(kept), labels=dict(collections.Counter(r['answer'] for r in kept)))
    return result, stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default='data/babi-zh-stage12/v1')
    parser.add_argument('--out', default='data/babi-zh-stage12/v2-global')
    parser.add_argument('--exclude-story', action='append', required=True)
    args = parser.parse_args()
    source, out = Path(args.source), Path(args.out)
    if out.exists() or out.resolve().is_relative_to(source.resolve()):
        raise ValueError('Preserve source and existing output directories')
    original_manifest = (source/'manifest.json').read_bytes()
    manifest = json.loads(original_manifest)
    inputs, buckets = {}, {}
    for task in ('size','information'):
        for step in (1,2):
            for split in ('train','dev','holdout'):
                bucket = f'{task}-step{step}.{split}'
                for mode in ('direct','proof'):
                    name = f'curriculum/{bucket}.{mode}.jsonl'
                    raw = (source/name).read_bytes()
                    if digest(raw) != manifest['files'][name]['sha256']:
                        raise ValueError('Source changed: '+name)
                    inputs[name] = [json.loads(line) for line in raw.decode('utf-8').splitlines()]
                buckets[bucket] = inputs[f'curriculum/{bucket}.direct.jsonl']
    selected, stats = select_rows(buckets, set(args.exclude_story))
    out.mkdir(parents=True)
    exported = {}
    for bucket, rows in selected.items():
        ids = {r['id'] for r in rows}
        for mode in ('direct','proof'):
            name = f'curriculum/{bucket}.{mode}.jsonl'
            exported[name] = [r for r in inputs[name] if r['id'] in ids]
            if {r['id'] for r in exported[name]} != ids:
                raise ValueError('Format lineage differs')
    for step in (1,2):
        for split in ('train','dev','holdout'):
            for mode in ('direct','proof'):
                name = f'curriculum/stage{step}.{split}.{mode}.jsonl'
                exported[name] = sorted([r for task in ('size','information') for r in
                                        exported[f'curriculum/{task}-step{step}.{split}.{mode}.jsonl']],
                                       key=lambda r:r['id'])
    files = {}
    for name, rows in sorted(exported.items()):
        raw = ''.join(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n' for r in rows).encode()
        path=out/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        files[name]=dict(sha256=digest(raw),rows=len(rows),split=name.split('.')[-3],format=name.split('.')[-2])
    for name in ('persona.json','vocabulary.txt'):
        raw=(source/name).read_bytes();(out/name).write_bytes(raw);files[name]=dict(sha256=digest(raw),bytes=len(raw))
    report=dict(version='babi-zh-stage12-v2-global-prefix-filter',source=args.source,
                source_manifest_sha256=digest(original_manifest),exclusion_policy=stats,
                script_sha256=digest(Path(__file__).read_bytes()),files=files,
                license='CC-BY-3.0; attribution and original source archive retained in ../v1',
                training_performed=False,inference_used=False)
    (out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(stats,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
