"""Read-only verify frozen local receipts, write a new verification file.

Mechanical replay only. Does not approve any essay or privacy/curriculum gate.
"""
import difflib
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def verify(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory / 'manifest.local-only.json').read_text(encoding='utf-8'))
    groups = {}
    for kind, desc in manifest['files'].items():
        path = directory / Path(desc['path']).name
        assert sha(path.read_bytes()) == desc['sha256']
        group = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
        assert len(group) == desc['rows']
        groups[kind] = group
    assert len(groups['reviews']) == len(groups['candidates']) + len(groups['isolated'])
    originals = {r['legacy_id']: r for r in groups['reviews']}
    assert len(originals) == len(groups['reviews'])
    operations = 0
    for row in groups['candidates']:
        source = originals[row['legacy_id']]
        assert source['original_body'] == row['original_body']
        assert source['source_grade'] == row['source_grade']
        work = row['original_body']
        assert sha(work) == row['original_body_sha256']
        for operation in row['operations']:
            assert sha(work) == operation['before_body_sha256']
            pos = operation['apply_current_offset']
            before, after = operation['before'], operation['after']
            assert work[pos:pos + len(before)] == before
            work = work[:pos] + after + work[pos + len(before):]
            assert sha(work) == operation['after_body_sha256']
            operations += 1
        assert work == row['body_raw'] and sha(work) == row['body_raw_sha256']
        reverse = work
        for operation in reversed(row['operations']):
            pos, after = operation['apply_current_offset'], operation['after']
            assert reverse[pos:pos + len(after)] == after
            reverse = reverse[:pos] + operation['before'] + reverse[pos + len(after):]
        assert reverse == row['original_body']
        diff = ''.join(difflib.unified_diff(row['original_body'].splitlines(keepends=True), work.splitlines(keepends=True), fromfile='exact-legacy-original', tofile='local-faithful-copyedit-candidate'))
        assert diff == row['full_unified_diff']
        assert not any(tag in work for tag in ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】'))
        assert '\r' not in work
    for row in groups['reviews']:
        assert sha(row['original_body']) == row['original_body_sha256']
        for quote in row['literal_evidence']:
            assert row['original_body'][quote['start']:quote['end']] == quote['quote']
        for name in ('training_ready', 'deployment', 'independent_review_pass', 'final_course_admission_pass', 'final_encoding_pass'):
            assert row[name] is False
        assert row['local_only'] is True and row['new_parent_count'] == 0
    result = dict(verified_manifest_sha256=sha((directory / 'manifest.local-only.json').read_bytes()),
                  original_reviews=len(groups['reviews']), candidates=len(groups['candidates']), isolated=len(groups['isolated']),
                  replayed_operations=operations, all_forward_reverse_diff_quote_hash_grade_checks_pass=True,
                  candidate_six_marker_and_CR_hits=0,
                  max_candidate_characters=max((len(r['body_raw']) for r in groups['candidates']), default=0),
                  semantic_or_privacy_approval_claimed=False, training_ready=False, deployment=False,
                  local_only=True, new_parent_count=0, finished_at=datetime.now().astimezone().isoformat())
    with (directory / 'verification.local-only.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    verify(sys.argv[1])
