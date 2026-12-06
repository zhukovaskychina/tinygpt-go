"""Independent mechanical readback of writing ledger, not prose approval."""
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def jsonlines(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line]


def main(directory):
    directory = Path(directory).resolve()
    summary = json.loads((directory / 'summary.json').read_text(encoding='utf-8'))
    source_manifest = json.loads((directory / 'source-file-inventory.json').read_text(encoding='utf-8'))
    source_data = {}
    for item in source_manifest['files']:
        path = ROOT / item['path']
        payload = path.read_bytes()
        assert sha(payload) == item['sha256'] and len(payload) == item['bytes'], item['path']
        source_data[item['path']] = json.loads(payload) if path.suffix == '.json' else [json.loads(line) for line in payload.decode().splitlines() if line]
    for name, item in summary['outputs'].items():
        path = directory / name
        assert sha(path.read_bytes()) == item['sha256'] and len(jsonlines(path)) == item['rows']

    def resolve(ref):
        key = ref['file'].replace('\\', '/')
        item = next(item for item in source_manifest['files'] if item['path'] == key)
        assert item['sha256'] == ref['file_sha256']
        values = source_data[key]
        row = values[ref['line_one_based'] - 1] if isinstance(values, list) else values
        assert sha(canon(row)) == ref['canonical_row_sha256']
        return row

    parents = jsonlines(directory / 'parents.selected.actual.jsonl')
    candidates = jsonlines(directory / 'rows.current-candidates.actual.jsonl')
    parent_map = {row['parent_document_id']: row for row in parents}
    assert len(parent_map) == len(parents) == summary['selected_unique_parent_count'] == 3209
    assert len(candidates) == summary['input_current_candidate_rows'] == 3550
    original_sources = {row['document_id']: row for row in source_data['data/balanced-writing-v1/plan/legacy.sources.jsonl']}
    old = [p for p in parents if p['group'] == 'legacy1939_original_format_only']
    assert len(old) == 1939
    for row in old:
        source = resolve(row['selected_source'])
        assert source['messages'] == original_sources[row['parent_document_id']]['original_row']['messages']
        assert row['selected_raw_body'] == row['selected_body_for_existing_messages'] == source['messages'][1]['content']
        assert source['retention_policy'] == row['retention_policy'] == 'user-authorized-format-only-originals-v1'
    raw_cr = raw_tag = 0
    tags = ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】')
    for row in parents:
        assert sha(row['selected_raw_body']) == row['selected_raw_body_sha256']
        assert len(row['selected_raw_body']) == row['raw_characters']
        if row['selected_body_for_existing_messages'] is not None:
            assert sha(row['selected_body_for_existing_messages']) == row['selected_message_body_sha256']
        assert row['training_ready'] is False and row['deployment'] is False
        assert row['no_new_fulltext_review'] is True
        assert row['no_blind_holdout_claim'] is True
        source = resolve(row['selected_source'])
        if row['group'] == 'body183':
            assert source['raw_body'] == row['selected_raw_body']
            assert source['source_job']['metadata']['grade'] == row['grade']
            assert row['query_rows'] == [] and row['selected_body_for_existing_messages'] is None
        raw_cr += row['selected_raw_body'].count('\r')
        raw_tag += sum(row['selected_raw_body'].count(tag) for tag in tags)
    assert raw_cr == raw_tag == 0
    selected = [row for row in candidates if row['selected_candidate']]
    pairs = [row for row in selected if row.get('messages')]
    excluded = [row for row in candidates if not row['selected_candidate']]
    assert len(selected) == 3542 and len(pairs) == 3359 and len(excluded) == 8
    assert {r['parent_document_id'] for r in excluded} == {'legacy-0105', 'legacy-0277', 'legacy-1357', 'legacy-1811'}
    assert len({row['row_id'] for row in candidates}) == len(candidates)
    messages_hashes = set()
    for row in pairs:
        parent = parent_map[row['parent_document_id']]
        assert [m['role'] for m in row['messages']] == ['user', 'assistant']
        query, answer = [m['content'] for m in row['messages']]
        assert sha(query) == row['query_sha256'] and sha(answer) == row['assistant_body_sha256']
        assert answer == parent['selected_body_for_existing_messages']
        assert row['split'] == parent['split'] and row['grade'] == parent['grade']
        digest = sha(canon(row['messages']))
        assert digest == row['messages_canonical_sha256'] and digest not in messages_hashes
        messages_hashes.add(digest)
        source = resolve(row['source'])
        if row['source_group_requested'] == 'base429extra92':
            assert query == source['final_query']['text'] and sha(answer) == source['body_sha256']
        else:
            assert row['messages'] == source['messages']
        assert all(tag not in query + answer for tag in tags)
        assert not any(character in query + answer for character in ('\r', '\n', '\ufffd'))
    assert len({row['selected_raw_body_sha256'] for row in parents}) == len(parents)
    assert len({sha(re.sub(r'\s', '', row['selected_raw_body'])) for row in parents}) == len(parents)
    assert Counter(row['group'] for row in parents) == summary['selected_parent_group_counts']
    assert sum(row['raw_characters'] for row in parents) == summary['unique_parent_raw_body_characters']
    assert len(jsonlines(directory / 'mechanical-provenance-pending.jsonl')) == 0
    assert len(jsonlines(directory / 'format-issues.jsonl')) == 0
    baseline = jsonlines(directory / 'base429.previous-version-inventory.actual429.jsonl')
    changes = [row for row in baseline if not row['baseline_body_current']]
    assert {row['parent_document_id'] for row in changes} == {'legacy-0105', 'legacy-0277', 'legacy-1357', 'legacy-1811', 'body-v7-plain-0177'}
    result = dict(finished_at=datetime.now().astimezone().isoformat(),
                  summary_sha256=sha((directory / 'summary.json').read_bytes()),
                  source_file_inventory_sha256=sha((directory / 'source-file-inventory.json').read_bytes()),
                  checked_frozen_source_files=len(source_manifest['files']),
                  checked_unique_parents=len(parents), checked_selected_Q_rows=len(pairs),
                  checked_body_only_pending_query=183, checked_unselected_adaptation_Q_rows=8,
                  all1939_messages_equal_exact_original_source=True,
                  all_output_files_source_rows_body_query_grade_split_hashes_consistent=True,
                  current_input_scope_unchanged=True, raw_body_CR_and_task_marker_hits=0,
                  actual_messages_task_marker_CR_LF_replacement_hits=0,
                  exact_message_and_raw_and_whitespace_body_duplicate_groups=0,
                  receipt_pending_rows=0, new_semantic_or_privacy_reviews=0,
                  final_Go_encoder_and_split_and_exposure_not_verified=True,
                  formal_training_ready_rows=0, deployment=False)
    with (directory / 'independent-mechanical-readback.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1])
