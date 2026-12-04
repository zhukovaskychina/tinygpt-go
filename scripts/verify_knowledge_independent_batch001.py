"""Fresh mechanical readback, not a second semantic reviewer or answer oracle."""
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode('utf-8')).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def main():
    manifest_path = OUT / 'content-review.manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    inventory = json.loads((OUT / 'content-source-file-inventory.json').read_text(encoding='utf-8'))
    for item in inventory:
        assert sha((ROOT / item['path']).read_bytes()) == item['sha256'], item['path']
    for name, spec in manifest['artifacts'].items():
        assert sha((OUT / name).read_bytes()) == spec['sha256']
        assert len(rows(OUT / name)) == spec['rows']
    source_path = ROOT / 'data/knowledge-course-v4/train.jsonl'
    raw_lines = source_path.read_bytes().splitlines()
    source = [json.loads(line) for line in raw_lines]
    assert len(source) == 5445
    index = rows(OUT / 'sample.actual100.source-index-v2.jsonl')
    receipts = rows(OUT / 'reviews.actual100.independent-content.jsonl')
    by_id = {r['source_question_id']: r for r in receipts}
    assert len(by_id) == len(receipts) == len(index) == 100
    assert [r['sample_position'] for r in receipts] == list(range(1, 101))
    exact_q_options = Counter()
    for ix, receipt in zip(index, receipts):
        row = ix['full_source_row']
        binding = receipt['source_binding']
        number = binding['source_line_one_based']
        assert source[number - 1] == row
        assert sha(raw_lines[number - 1]) == binding['source_line_utf8_sha256']
        assert sha(canonical(row)) == binding['source_row_canonical_sha256'] == ix['source_row_canonical_sha256']
        assert receipt['source_question'] == row['source_question']
        assert receipt['source_options'] == row['source_options']
        assert receipt['source_messages'] == row['messages']
        assert receipt['source_gold_index'] == row['gold_index']
        assert receipt['source_gold_option_text'] == row['source_options'][row['gold_index']]
        assert receipt['source_split'] == row['split'] == 'train'
        assert receipt['grade'] == row['grade'] and receipt['subject'] == row['science_subject']
        assert row['source_question'] in row['messages'][0]['content']
        assert sha(canonical(row['messages'])) == binding['source_messages_sha256']
        if row['question_type'] == '选择题':
            for letter, text in zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ', row['source_options']):
                assert f'{letter}.{text}' in row['messages'][0]['content']
            answer = row['messages'][1]['content']
            assert answer.startswith(chr(65 + row['gold_index']) + '：')
            assert row['gold_option_text'] in answer
        else:
            assert row['question_type'] == '判断题'
            assert row['source_options'][row['gold_index']] in ('Yes', 'No', '正确', '错误')
            truth = row['source_options'][row['gold_index']] in ('Yes', '正确')
            assert row['messages'][1]['content'] == ('正确。' if truth else '错误。')
        assert receipt['full_question_and_all_options_read'] is True
        assert receipt['blind_review'] is False
        assert receipt['source_answer_visible_to_reviewer'] is True
        assert receipt['training_ready'] is receipt['deployment'] is False
        exact_q_options[sha(canonical([row['source_question'], row['source_options']]))] += 1
        for evidence in receipt['prior_exact47_review_evidence']:
            prior_path = ROOT / evidence['file']
            assert sha(prior_path.read_bytes()) == evidence['file_sha256']
            prior = rows(prior_path)[evidence['line'] - 1]
            assert sha(canonical(prior)) == evidence['canonical_row_sha256']
            assert prior['source_row_sha256'] == binding['source_row_canonical_sha256']
            assert prior['question'] == row['source_question']
            assert [x['text'] for x in prior['options']] == row['source_options']
    candidates = rows(OUT / 'originals.actual78.content-selectable-candidate.jsonl')
    corrections = rows(OUT / 'answer-corrections.actual2.pending-independent-review.jsonl')
    holds = rows(OUT / 'holds.actual20.excluded.jsonl')
    assert len(candidates) == 78 and len(corrections) == 2 and len(holds) == 20
    partition = [x['id'] for x in candidates + corrections] + [x['source_question_id'] for x in holds]
    assert len(partition) == len(set(partition)) == 100 and set(partition) == set(by_id)
    forbidden = json.loads((ROOT / 'data/balanced-writing-v1/plan/forbidden_entities.json').read_text(encoding='utf-8'))
    for row in candidates + corrections:
        original = row['original_full_source_row']
        receipt = by_id[row['id']]
        assert row['source_binding'] == receipt['source_binding']
        assert sha(canonical(receipt)) == row['review_receipt_canonical_sha256']
        assert row['grade'] == original['grade'] and row['source_subject'] == original['science_subject']
        assert row['messages'][0] == original['messages'][0]
        if row in candidates:
            assert receipt['decision'] == 'accept_original'
            assert row['messages'] == original['messages']
        else:
            assert receipt['decision'] == 'propose_answer_correction'
            assert row['new_gold_index'] == receipt['proposed_expected_index'] == 1
            assert row['source_gold_index'] == original['gold_index'] == 0
            assert row['messages'][1] == dict(role='assistant', content='错误。')
            assert row['operations'] == [dict(role='assistant', message_index=1, before='正确。', after='错误。', reason=receipt['independent_reason'])]
            assert row['non_author_answer_review_pass'] is False
            assert sha(canonical(row['messages'])) == row['new_messages_sha256']
        text = ''.join(message['content'] for message in row['messages'])
        assert not any(tag in text for tag in ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】'))
        assert not any(name in text for name in forbidden)
        assert not any(ch in text for ch in ('\r', '\n', '\ufffd'))
        assert row['training_ready'] is row['deployment'] is False
    result = dict(finished_at=datetime.now().astimezone().isoformat(), source_rows=5445, sampled_source_ids=100,
                  source_files_rehashed=len(inventory), exact_question_option_content_groups=len(exact_q_options),
                  exact_question_option_duplicate_groups=sum(n > 1 for n in exact_q_options.values()),
                  full_source_line_and_canonical_sha_replay=True, original_messages_unchanged_count=78,
                  question_or_option_changed_count=0, answer_only_pending_change_count=2, excluded_hold_count=20,
                  partitions_disjoint_and_exhaustive=True, exact_prior47_identity_replayed_count=3,
                  source_answer_format_and_option_text_binding=True, original_grade_subject_train_identity_unchanged=True,
                  six_tag_cr_lf_replacement_character_and_640_name_occurrences=0,
                  no_final_codec_or_semantic_second_approval=True, teacher_calls=0, student_training_started=False,
                  training_ready=False, deployment=False, manifest_sha256=sha(manifest_path.read_bytes()))
    with (OUT / 'independent-mechanical-readback.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
