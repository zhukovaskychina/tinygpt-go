"""Independent source-field fidelity check, without importing the builder."""
import collections
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def verify():
    raw_path = ROOT / 'data/course-expansion-sources-v1/character-facts/word.json'
    dataset = ROOT / 'data/character-knowledge-v1'
    raw = json.loads(raw_path.read_text(encoding='utf-8'))
    vocabulary = json.loads((ROOT / 'out/units-contract-20m-20261203/reference/run1-vocab.json').read_text(encoding='utf-8'))['vocabulary']
    grouped = collections.defaultdict(list)
    for row in raw:
        ch = row.get('word', '')
        if len(ch) == 1 and ch in vocabulary and 0x4E00 <= ord(ch) <= 0x9FFF:
            grouped[ch].append(row)
    expected = {}
    for ch, entries in grouped.items():
        strokes = {r.get('strokes', '') for r in entries}
        radicals = {r.get('radicals', '') for r in entries}
        readings = {r.get('pinyin', '').replace('ɡ', 'g') for r in entries}
        if len(strokes) == 1:
            number = next(iter(strokes))
            if number.isdecimal() and 1 <= int(number) <= 64:
                expected[ch, 'character_strokes'] = f'{int(number)}画。'
        if len(radicals) == 1:
            radical = next(iter(radicals))
            if radical and len(radical) <= 2 and not any(c.isspace() for c in radical):
                expected[ch, 'character_radical'] = radical + '。'
        alternate = any('另见' in e.get('explanation', '') + e.get('more', '') for e in entries)
        if len(readings) == 1 and not alternate:
            reading = next(iter(readings))
            if re.fullmatch('[a-zāáǎàōóǒòēéěèīíǐìūúǔùǖǘǚǜüńňǹḿê]+', reading):
                expected[ch, 'character_pronunciation'] = reading + '。'
    train = [json.loads(line) for line in (dataset / 'train.jsonl').open(encoding='utf-8')]
    memory = [json.loads(line) for line in (dataset / 'eval.memory.jsonl').open(encoding='utf-8')]
    actual, ids = {}, set()
    for row in train:
        key = row['character'], row['category']
        assert key not in actual and row['id'] not in ids
        actual[key] = row['messages'][1]['content']
        ids.add(row['id'])
        assert row['split'] == 'train'
        assert [m['role'] for m in row['messages']] == ['user', 'assistant']
        assert all('\n' not in m['content'] and '\r' not in m['content'] for m in row['messages'])
        q = {'character_strokes': f'“{key[0]}”字一共有几画？',
             'character_radical': f'“{key[0]}”字的部首是什么？',
             'character_pronunciation': f'请给出“{key[0]}”字的一种字典读音。'}[key[1]]
        assert row['messages'][0]['content'] == q
    assert actual == expected and len(memory) == len(train)
    for original, case in zip(train, memory):
        assert case['id'] == original['id'] + '-memory'
        assert case['document_id'] == original['document_id']
        assert case['split'] == 'opened-dev'
        assert case['messages'][1] == original['messages'][1]
        assert case['messages'][0]['content'] == '请简要回答：' + original['messages'][0]['content']
    fixed = {'人': 2, '口': 3, '木': 4, '日': 4, '月': 4, '山': 3,
             '水': 4, '火': 4, '土': 3, '大': 3, '小': 3, '中': 4}
    for ch, n in fixed.items():
        assert actual[ch, 'character_strokes'] == f'{n}画。'
    source_manifest = json.loads((raw_path.parent / 'source-manifest.json').read_text(encoding='utf-8'))
    payload = raw_path.read_bytes()
    git_blob = hashlib.sha1(b'blob ' + str(len(payload)).encode() + b'\0' + payload).hexdigest()
    assert git_blob == source_manifest['git_blob']
    assert hashlib.sha256(payload).hexdigest() == source_manifest['sha256']
    manifest = json.loads((dataset / 'manifest.json').read_text(encoding='utf-8'))
    for name, sha in manifest['files'].items():
        assert hashlib.sha256((dataset / name).read_bytes()).hexdigest() == sha
    return {'source_field_fidelity_pass': True, 'raw_rows': len(raw), 'eligible_characters': len(grouped),
            'facts': len(train), 'characters': len({r['character'] for r in train}),
            'categories': dict(collections.Counter(r['category'] for r in train)),
            'memory_rows': len(memory), 'fixed12_strokes_pass': True, 'git_blob_sha1': git_blob,
            'model_executed': False, 'source_definitions_copied_into_messages': False}


if __name__ == '__main__':
    report = verify()
    out = Path(__file__).parent / 'character-source-fields-recheck.json'
    with out.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
