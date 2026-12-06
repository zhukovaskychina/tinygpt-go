"""Mechanically bind the parent's independent answer verdict; no semantic changes."""
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def read(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def reference(path, number, row):
    return dict(file=str(path.relative_to(ROOT)).replace('\\', '/'), file_sha256=sha(path.read_bytes()),
                line=number, canonical_row_sha256=sha(canonical(row)))


def main():
    prior_path = HERE / 'current-source-selection.actual100.index-v2.jsonl'
    current = read(prior_path)
    parent_path = HERE / 'root-nonauthor-answer-review-v1/reviews.actual2.jsonl'
    corrected_path = HERE / 'root-nonauthor-answer-review-v1/answer-correction.actual1.content-reviewed.jsonl'
    assert sha(parent_path.read_bytes()) == 'ba79c2e2d51c0efb15a46f3310957ca2f3b5b6b02f7c74fc0bcc35885697c330'
    assert sha(corrected_path.read_bytes()) == 'd5d3c8e774dbd73febe29190704dfddeb2cfb7c094d6bdc7281d562bdbe9e9ca'
    parent_rows = read(parent_path)
    corrected = read(corrected_path)[0]
    assert [row['id'] for row in parent_rows] == ['csq-10965', 'csq-10579']
    assert parent_rows[0]['decision'] == 'hold_ambiguous_scope'
    assert parent_rows[1]['decision'] == 'accept_answer_only_correction'
    assert corrected['non_author_answer_review_pass'] is True
    assert corrected['root_review_reference']['canonical_row_sha256'] == sha(canonical(parent_rows[1]))
    assert corrected['root_review_reference']['sha256'] == sha(parent_path.read_bytes())
    assert corrected['messages'] == parent_rows[1]['full_candidate']['messages']
    assert corrected['original_full_source_row'] == parent_rows[1]['full_candidate']['original_full_source_row']
    selected_rows = []
    for item in current:
        item['prior_index_v2'] = reference(prior_path, item['sample_position'], read(prior_path)[item['sample_position'] - 1])
        if item['sample_position'] == 65:
            item['formal_non_author_scope_receipt'] = reference(parent_path, 1, parent_rows[0])
            assert item['current_decision'] == 'hold' and item['current_source_version'] is None
        elif item['sample_position'] == 67:
            for key in ('parent_independent_answer_check_communicated', 'parent_check_summary', 'formal_non_author_receipt_binding_pending'):
                item.pop(key, None)
            item['current_decision'] = 'accept_answer_correction_content_reviewed'
            item['currently_selectable_answer_correction'] = True
            item['formal_non_author_receipt_binding'] = reference(parent_path, 2, parent_rows[1])
            item['current_source_version'] = dict(**reference(corrected_path, 1, corrected),
                                                  messages_sha256=sha(canonical(corrected['messages'])))
            assert item['source_binding'] == corrected['source_binding']
        if item['current_source_version']:
            version = item['current_source_version']
            path = ROOT / version['file'] if version['file'].startswith('data/') else HERE / version['file']
            assert sha(path.read_bytes()) == version['file_sha256']
            row = read(path)[version['line'] - 1]
            assert sha(canonical(row)) == version['canonical_row_sha256']
            assert row['id'] == item['source_question_id']
            assert sha(canonical(row['messages'])) == version['messages_sha256']
            assert row['source_binding'] == item['source_binding']
            assert row['messages'][0] == row['original_full_source_row']['messages'][0]
            assert row['grade'] == item['grade'] and row['source_subject'] == item['source_subject']
            item['effective_gold_index'] = row.get('new_gold_index', row['original_full_source_row']['gold_index'])
            selected_rows.append((item, row))
    assert len(selected_rows) == 79
    assert Counter(row['current_decision'] for row in current) == Counter(accept_original=78, hold=21, accept_answer_correction_content_reviewed=1)
    assert len({row['source_question_id'] for row in current}) == 100
    output = HERE / 'current-source-selection.actual100.index-v3.jsonl'
    with output.open('x', encoding='utf-8', newline='\n') as stream:
        for row in current:
            stream.write(canonical(row) + '\n')
    summary = dict(finished_at=datetime.now().astimezone().isoformat(),
                   current_index_sha256=sha(output.read_bytes()), prior_index_v2_sha256=sha(prior_path.read_bytes()),
                   exact_source_parents=100, current_content_selectable_parents=79,
                   unchanged_original_question_answer=78, non_author_reviewed_answer_correction=1, holds=21,
                   counts_by_grade=dict(Counter(str(item['grade']) for item, _ in selected_rows)),
                   counts_by_source_subject=dict(Counter(item['source_subject'] for item, _ in selected_rows)),
                   current_message_content_characters=sum(len(m['content']) for _, row in selected_rows for m in row['messages']),
                   current_max_message_content_characters=max(sum(len(m['content']) for m in row['messages']) for _, row in selected_rows),
                   root_review_file_sha256=sha(parent_path.read_bytes()),
                   corrected67_source_file_sha256=sha(corrected_path.read_bytes()),
                   both_parent_receipt_rows_and_current_versions_exactly_replayed=True,
                   historical_first100_verdict_and_two_authored_answer_candidates_unchanged=True,
                   statement_scope_not_automatically_rewritten_to_universal_quantifier=True,
                   source_question_and_options_edits=0, source_grade_subject_train_identity_unchanged=True,
                   new_teacher_or_student_generation_calls=0, final_adapter_codec_split_and_exposure_pending=True,
                   training_ready=False, deployment=False)
    with (HERE / 'current-selection.summary-v3.json').open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
