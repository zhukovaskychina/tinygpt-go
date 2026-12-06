"""Prepare separate concise-answer and explicit-method views from vetted math rows."""

import argparse
import copy
from collections import Counter
import hashlib
import json
from pathlib import Path

from validate_elementary_algorithm_math import checked_row


def convert(row):
    _, mode, value, _, _ = checked_row(row)
    if row['answer'] != value:
        raise ValueError('Stored answer differs from the independently verified value')
    if mode == 'proof':
        return row

    revised = copy.deepcopy(row)
    prefix = '答案：'
    revised['format'] = 'direct'
    revised['messages'][1]['content'] = f'{prefix}{value}。'
    revised['answer_spans'] = [dict(message_index=1, start=len(prefix), end=len(prefix) + len(value))]
    return revised


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    options = parser.parse_args()
    source_manifest = json.loads((options.source / 'manifest.json').read_bytes())
    options.out.mkdir(exist_ok=False)
    files = {}
    for split, expected_facts in (('train', 8000), ('dev', 800)):
        source = options.source / f'{split}.jsonl'
        data = source.read_bytes()
        parent_sha = hashlib.sha256(data).hexdigest()
        if source_manifest['files'][source.name]['sha256'] != parent_sha:
            raise ValueError(f'Frozen input differs: {source}')
        seen = set()
        views = Counter()
        view_pairs = {}
        output = options.out / source.name
        with output.open('xb') as stream:
            for line in data.splitlines(keepends=True):
                row = json.loads(line)
                if row['id'] in seen or row['split'] != ('train' if split == 'train' else 'opened-dev'):
                    raise ValueError(f'Duplicate row or split mismatch: {row["id"]}')
                seen.add(row['id'])
                mode = row['metadata']['view']
                views[mode] += 1
                view_pairs.setdefault(row['fact_id'], set()).add(mode)
                revised = convert(row)
                if mode == 'proof':
                    stream.write(line)
                else:
                    encoded = json.dumps(revised, ensure_ascii=False, separators=(',', ':')).encode('utf8')
                    stream.write(encoded + b'\n')
        if views != {'natural': expected_facts, 'proof': expected_facts} or len(view_pairs) != expected_facts or any(len(pair) != 2 for pair in view_pairs.values()):
            raise ValueError(f'Unexpected fact or view counts in {split}')
        files[split] = dict(path=output.name, sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                            parent_sha256=parent_sha, rows=len(seen), distinct_facts=len(view_pairs),
                            direct_rows=views['natural'], unchanged_proof_rows=views['proof'])
    report = dict(schema='elementary-algorithm-response-contract-draft-v1', files=files,
                  student_updates=0, training_ready=False, deployment=False,
                  contract='A natural question targets its concise final value, precision, and unit. An explicit process request targets its complete verified derivation.')
    path = options.out / 'manifest.json'
    with path.open('x', encoding='utf8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
